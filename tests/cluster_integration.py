"""Проверяет появление новой ноды, реплику, обнаружение отказа и возвращение."""
import json
import time
import urllib.request
import uuid
from integration import compose, upload, wait


def members():
    with urllib.request.urlopen("http://localhost:8001/cluster/members", timeout=3) as response:
        return json.load(response)


def await_status(status, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        entries = members()
        found = None
        for entry in entries:
            if entry["node_id"] == "node-3" and entry["status"] == status:
                found = entry
                break
        if found:
            print("PASS: node-3", status, flush=True)
            return
        time.sleep(0.5)
    raise AssertionError(f"node-3 не перешла в {status}: {entries}")


def main():
    compose("up", "-d", "--build", "--wait")
    compose("--profile", "extra", "up", "-d", "--build", "--wait", "node-3")
    await_status("alive")
    original = (uuid.uuid4().hex * 3000).encode()
    result = upload("http://localhost:8001", original)
    assert "http://node-3:8000" in result["replicas"]
    with urllib.request.urlopen("http://localhost:8003/files/" + result["cid"], timeout=30) as response:
        assert response.read() == original
    print("PASS: новая нода получает реплику", flush=True)
    try:
        compose("stop", "node-3")
        await_status("dead")
    finally:
        compose("start", "node-3")
        wait("http://localhost:8003/health")
    await_status("alive")


if __name__ == "__main__":
    main()
