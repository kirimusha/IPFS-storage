"""HTTP-ручки. Swagger доступен по /docs у каждой ноды."""
import threading
import time
import json
import httpx
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Body
from fastapi.responses import Response, JSONResponse
from .config import Settings
from .storage import Storage
from .peer import PeerClient
from .membership import Membership
from .service import FileService, ReplicationError
from .validator import Validator

validator = Validator()

settings = Settings()


app = FastAPI(title="IPFS storage node")


def start_application():
    """Подготовить базу, HTTP-клиент и запустить проверку нод."""
    storage = Storage(settings.database_url)
    for attempt in range(30):
        try:
            storage.initialize()
            break
        except Exception:
            if attempt == 29:
                raise
            time.sleep(1)

    client = httpx.Client(timeout=5)
    membership = Membership(settings, client)
    peers = PeerClient(client)
    service = FileService(settings, storage, peers, membership)

    app.state.storage = storage
    app.state.client = client
    app.state.membership = membership
    app.state.service = service

    stop_event = threading.Event()
    worker = threading.Thread(
        target=membership.run,
        args=(stop_event,),
        daemon=True,
    )
    app.state.stop_event = stop_event
    app.state.worker = worker
    worker.start()


def stop_application():
    """Остановить проверку нод и закрыть HTTP-клиент."""
    app.state.stop_event.set()
    app.state.worker.join()
    app.state.client.close()


app.router.add_event_handler("startup", start_application)
app.router.add_event_handler("shutdown", stop_application)


def invalid(request, error):
    return JSONResponse(status_code=422, content={"detail": str(error)})


def missing(request, error):
    return JSONResponse(status_code=404, content={"detail": str(error)})


def replication_failed(request, error):
    return JSONResponse(status_code=503, content={"detail": str(error)})


app.add_exception_handler(ValueError, invalid)
app.add_exception_handler(FileNotFoundError, missing)
app.add_exception_handler(ReplicationError, replication_failed)


@app.get("/health", tags=["Состояние"])
def health():
    return {"status": "ok", "node_id": settings.node_id}


@app.put("/files", tags=["Файлы"])
def upload(file: UploadFile = File(...), recording_started_at: str = Form(None), recording_ended_at: str = Form(None)):
    """Сохранить файл и дождаться хотя бы одной подтверждённой реплики."""
    data = file.file.read(settings.max_file_size + 1)
    file.file.close()
    if len(data) > settings.max_file_size:
        raise HTTPException(413, "Файл слишком большой")
    return app.state.service.upload(data, recording_started_at, recording_ended_at)


@app.get("/files/{cid}", tags=["Файлы"])
def download(cid: str):
    data = app.state.service.download(cid)
    return Response(data, media_type="application/octet-stream", headers={"Content-Disposition": 'attachment; filename="download.bin"'})


@app.get("/manifests/{cid}", tags=["Обмен данными"])
def manifest(cid: str):
    """Отдать локальный манифест. Без переадресации, чтобы не создавать циклы."""
    validator.cid(cid)
    raw = app.state.storage.get_manifest(cid)
    if raw is None:
        raise FileNotFoundError("Локальный манифест не найден")
    return Response(raw, media_type="application/json")


@app.get("/blocks/{cid}", tags=["Обмен данными"])
def block(cid: str):
    validator.cid(cid)
    data = app.state.storage.get_block(cid)
    if data is None:
        raise FileNotFoundError("Локальный блок не найден")
    return Response(data, media_type="application/octet-stream")



@app.put("/internal/blocks/{cid}", tags=["Репликация"])
def receive_block(cid: str, data: bytes = Body(..., media_type="application/octet-stream", max_length=settings.chunk_size)):
    validator.block(cid, data)
    app.state.storage.put_block(cid, data)
    return {"stored": cid}


@app.put("/internal/manifests/{cid}", tags=["Репликация"])
def receive_manifest(cid: str, data: bytes = Body(..., media_type="application/octet-stream", max_length=settings.max_file_size)):
    validator.block(cid, data)
    value = json.loads(data)
    validator.manifest(value)
    for block_cid in value["chunks"]:
        if app.state.storage.get_block(block_cid) is None:
            raise HTTPException(409, "Сначала нужно передать все чанки")
    app.state.storage.put_manifest(cid, data)
    return {"stored": cid}


@app.get("/cluster/members", tags=["SWIM-подобный протокол"])
def members():
    return app.state.membership.snapshot()


@app.post("/cluster/join", tags=["SWIM-подобный протокол"])
def join(record: dict):
    app.state.membership.merge([record])
    return app.state.membership.snapshot()


@app.get("/cluster/ping", tags=["SWIM-подобный протокол"])
def ping():
    return app.state.membership.self_record()


@app.post("/cluster/ping-req", tags=["SWIM-подобный протокол"])
def ping_req(body: dict):
    """Посредник проверяет только уже известную ему ноду."""
    target = app.state.membership.get_member(body.get("node_id"))
    if target is None or target["node_id"] == settings.node_id:
        raise HTTPException(404, "Неизвестный участник")
    try:
        return app.state.membership.ping(target["url"], settings.probe_timeout * 0.75)
    except (httpx.HTTPError, ValueError) as error:
        raise HTTPException(504, "Посредник не получил ACK") from error


@app.post("/cluster/gossip", tags=["SWIM-подобный протокол"])
def gossip(entries: list[dict]):
    app.state.membership.merge(entries)
    return app.state.membership.snapshot()
