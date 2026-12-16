"""Список нод и фоновая проверка. Все методы обычные, без async/await.
Фоновый поток запускается в main.py. RLock защищает общий список участников.
"""
import logging
import threading
import time
import httpx
from .validator import Validator

validator = Validator()

log = logging.getLogger(__name__)
STATUS_PRIORITY = {"alive": 0, "suspect": 1, "dead": 2}


class Membership:
    def __init__(self, settings, client):
        self.settings = settings
        self.client = client
        self.members = {}
        self.suspected_at = {}
        self.index = 0
        self.lock = threading.RLock()
        self.self_record()

    def self_record(self):
        """Обновить свою запись: новая версия опровергает старые подозрения."""
        with self.lock:
            old = self.members.get(self.settings.node_id)
            version = time.time_ns()
            if old is not None and version <= old["incarnation"]:
                version = old["incarnation"] + 1
            record = {
                "node_id": self.settings.node_id,
                "url": self.settings.node_url.rstrip("/"),
                "incarnation": version,
                "status": "alive",
            }
            self.members[self.settings.node_id] = record
            return record.copy()

    def snapshot(self):
        """Копия списка: её можно читать, пока другой поток обновляет оригинал."""
        with self.lock:
            result = []
            for record in self.members.values():
                result.append(record.copy())
            return result

    def get_member(self, node_id):
        with self.lock:
            record = self.members.get(node_id)
            if record is None:
                return None
            return record.copy()

    def is_newer(self, incoming, current):
        if current is None:
            return True
        if incoming["incarnation"] != current["incarnation"]:
            return incoming["incarnation"] > current["incarnation"]
        return STATUS_PRIORITY[incoming["status"]] > STATUS_PRIORITY[current["status"]]

    def merge(self, entries):
        """Принять более свежие сведения из JOIN, ACK или GOSSIP."""
        with self.lock:
            for entry in entries:
                validator.member(entry)
                node_id = entry["node_id"]
                old = self.members.get(node_id)
                if node_id == self.settings.node_id:
                    if entry["status"] != "alive" and entry["incarnation"] >= old["incarnation"]:
                        self.members[node_id] = entry.copy()
                        self.self_record()
                    continue
                if not self.is_newer(entry, old):
                    continue
                self.members[node_id] = entry.copy()
                if entry["status"] == "suspect":
                    if node_id not in self.suspected_at:
                        self.suspected_at[node_id] = time.monotonic()
                else:
                    self.suspected_at.pop(node_id, None)
                if old is None or old["status"] != entry["status"]:
                    log.warning("member %s: %s", node_id, entry["status"])

    def peer_urls(self):
        urls = []
        records = self.snapshot()
        for record in records:
            if record["node_id"] == self.settings.node_id:
                continue
            if record["status"] == "alive" and record["url"] not in urls:
                urls.append(record["url"])
        seed = self.settings.peer_url.rstrip("/")
        seed_is_known = False
        for record in records:
            if record["url"] == seed:
                seed_is_known = True
        if seed and seed != self.settings.node_url.rstrip("/") and not seed_is_known:
            urls.append(seed)
        return urls

    def join(self):
        """Знакомство при запуске и повторное знакомство после потери связи."""
        urls = self.peer_urls()
        seed = self.settings.peer_url.rstrip("/")
        if seed and seed not in urls:
            urls.append(seed)
        own_record = self.self_record()
        for url in urls:
            if url == self.settings.node_url.rstrip("/"):
                continue
            try:
                response = self.client.post(
                    url + "/cluster/join", json=own_record,
                    timeout=self.settings.probe_timeout,
                )
                response.raise_for_status()
                self.merge(response.json())
            except (httpx.HTTPError, ValueError):
                continue

    def ping(self, url, timeout):
        response = self.client.get(url + "/cluster/ping", timeout=timeout)
        response.raise_for_status()
        record = response.json()
        validator.member(record)
        return record

    def find_relay(self, target_id):
        """Посредник — доступная нода, отличная от нас и проверяемой ноды."""
        for record in self.snapshot():
            if record["node_id"] == self.settings.node_id:
                continue
            if record["node_id"] == target_id:
                continue
            if record["status"] == "alive":
                return record
        return None

    def accept_ack(self, record, target_id):
        validator.member(record)
        if record["node_id"] != target_id:
            raise ValueError("Ответила другая нода")
        self.merge([record])

    def probe(self, target):
        """Сначала прямой PING, затем через посредника, затем подозрение."""
        node_id = target["node_id"]
        try:
            record = self.ping(target["url"], self.settings.probe_timeout)
            self.accept_ack(record, node_id)
            return
        except (httpx.HTTPError, ValueError):
            pass

        relay = self.find_relay(node_id)
        if relay is not None:
            try:
                response = self.client.post(
                    relay["url"] + "/cluster/ping-req",
                    json={"node_id": node_id},
                    timeout=self.settings.probe_timeout,
                )
                response.raise_for_status()
                self.accept_ack(response.json(), node_id)
                return
            except (httpx.HTTPError, ValueError):
                pass

        with self.lock:
            record = self.members[node_id].copy()
            if record["status"] == "alive":
                record["status"] = "suspect"
                self.merge([record])

    def expire_suspicions(self):
        with self.lock:
            now = time.monotonic()
            for node_id, started in list(self.suspected_at.items()):
                if now - started >= self.settings.suspicion_timeout:
                    record = self.members[node_id].copy()
                    record["status"] = "dead"
                    self.merge([record])

    def gossip(self):
        """Передать список участников известным доступным напарникам."""
        records = self.snapshot()
        for url in self.peer_urls():
            try:
                response = self.client.post(
                    url + "/cluster/gossip", json=records,
                    timeout=self.settings.probe_timeout,
                )
                response.raise_for_status()
                self.merge(response.json())
            except (httpx.HTTPError, ValueError):
                continue

    def next_member(self):
        records = []
        for record in self.snapshot():
            if record["node_id"] != self.settings.node_id and record["status"] != "dead":
                records.append(record)
        records.sort(key=lambda record: record["node_id"])
        if not records:
            return None
        record = records[self.index % len(records)]
        self.index += 1
        return record

    def run(self, stop_event):
        """Этот цикл работает в отдельном потоке, пока сервер обслуживает HTTP."""
        last_join = 0
        while not stop_event.is_set():
            started = time.monotonic()
            try:
                if started - last_join >= 5:
                    self.join()
                    last_join = started
                target = self.next_member()
                if target is not None:
                    self.probe(target)
                self.expire_suspicions()
                self.gossip()
            except Exception:
                log.exception("Ошибка проверки; следующий цикл продолжит работу")
            elapsed = time.monotonic() - started
            pause = max(0.05, self.settings.probe_interval - elapsed)
            stop_event.wait(pause)
