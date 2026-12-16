"""Проверки на границах приложения; ошибки превращаются в HTTP 422."""
import re
from datetime import datetime
from urllib.parse import urlparse
from .content import calculate_cid


class Validator:
    def cid(self, value):
        if not isinstance(value, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
            raise ValueError("Некорректный CID: ожидается sha256 и 64 hex-символа")

    def block(self, cid, data):
        self.cid(cid)
        if calculate_cid(data) != cid:
            raise ValueError("Байты не соответствуют CID")

    def recording(self, start, end):
        if start is None and end is None:
            return
        if not start or not end:
            raise ValueError("Нужно передать и начало, и конец записи")
        try:
            a = datetime.fromisoformat(start.replace("Z", "+00:00"))
            b = datetime.fromisoformat(end.replace("Z", "+00:00"))
        except (ValueError, AttributeError) as error:
            raise ValueError("Некорректное время записи") from error
        if a.tzinfo is None or b.tzinfo is None or b < a:
            raise ValueError("Укажите часовой пояс; конец не должен быть раньше начала")

    def manifest(self, value):
        if not isinstance(value, dict):
            raise ValueError("Манифест должен быть JSON-объектом")
        if type(value.get("size")) is not int or value["size"] < 0:
            raise ValueError("Некорректный размер файла")
        if not isinstance(value.get("chunks"), list):
            raise ValueError("chunks должен быть списком CID")
        for cid in value["chunks"]:
            self.cid(cid)
        if bool(value["size"]) != bool(value["chunks"]):
            raise ValueError("Размер и список чанков противоречат друг другу")
        self.recording(value.get("recording_started_at"), value.get("recording_ended_at"))

    def member(self, value):
        if not isinstance(value, dict):
            raise ValueError("Некорректная запись участника")
        if not isinstance(value.get("node_id"), str) or not value["node_id"]:
            raise ValueError("Нужен node_id")
        if not isinstance(value.get("url"), str):
            raise ValueError("Адрес ноды должен быть строкой")
        url = urlparse(value["url"])
        if url.scheme != "http" or not url.hostname or url.username or url.password or url.path not in ("", "/") or url.query or url.fragment:
            raise ValueError("Адрес ноды должен иметь вид http://host:port")
        if type(value.get("incarnation")) is not int or value["incarnation"] < 0:
            raise ValueError("Нужна версия участника (incarnation)")
        if value.get("status") not in ("alive", "suspect", "dead"):
            raise ValueError("Неизвестное состояние участника")
