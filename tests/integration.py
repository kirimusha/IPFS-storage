"""Один запуск: загрузить, остановить node-1, скачать с node-2 и сравнить.
Запуск с Mac: python3 tests/integration.py. Нужен только Python и Docker Compose.
"""
import json
import subprocess
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def compose(*args):
    subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True)


def wait(url, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError(f"Не дождались {url}")


def upload(url, data):
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"test.bin\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode() + data + f"\r\n--{boundary}--\r\n".encode())
    request = urllib.request.Request(url + "/files", data=body, method="PUT", headers={"Content-Type":f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.load(response)


def main():
    compose("up", "-d", "--build", "--wait")
    original = bytes(range(256)) * 600 + b"replication-test"
    result = upload("http://localhost:8001", original)
    cid = result["cid"]
    print("Загружено:", cid, "Реплики:", result["replicas"], flush=True)
    try:
        compose("stop", "node-1")
        with urllib.request.urlopen("http://localhost:8002/files/" + cid, timeout=30) as response:
            assert response.read() == original, "Содержимое отличается"
        print("PASS: node-1 остановлена, node-2 вернула исходные байты.", flush=True)
        # Пересоздаём контейнер второй ноды, но оставляем volume базы.
        compose("up", "-d", "--force-recreate", "--no-deps", "--wait", "node-2")
        wait("http://localhost:8002/health")
        with urllib.request.urlopen("http://localhost:8002/files/" + cid, timeout=30) as response:
            assert response.read() == original
        print("PASS: данные доступны после пересоздания контейнера.", flush=True)
    finally:
        compose("start", "node-1")
        wait("http://localhost:8001/health")


if __name__ == "__main__":
    main()
