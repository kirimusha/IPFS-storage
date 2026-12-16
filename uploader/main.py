"""Uploader создаёт WAV на сервере и загружает его на ipfs-node."""
import os
from pathlib import Path
import httpx
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, Response
from ipfs_node.validator import Validator
from .audio import create_wav

validator = Validator()

app = FastAPI(title="Audio uploader")
NODE_URL = os.getenv("IPFS_NODE_URL", "http://node-1:8000")
MAX_PCM = 20 * 1024 * 1024 - 44


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/recordings", tags=["Аудио"])
def recording(file: UploadFile = File(...), sample_rate: int = Form(...), recording_started_at: str = Form(...), recording_ended_at: str = Form(...)):
    """Принимает PCM, создаёт WAV и передаёт файл и время записи ноде."""
    pcm = file.file.read(MAX_PCM + 1)
    file.file.close()
    if len(pcm) > MAX_PCM:
        raise HTTPException(413, "Запись слишком длинная")
    try:
        validator.recording(recording_started_at, recording_ended_at)
        wav = create_wav(pcm, sample_rate)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    try:
        with httpx.Client(timeout=90) as client:
            response = client.put(f"{NODE_URL}/files", files={"file": ("recording.wav", wav, "audio/wav")}, data={"recording_started_at": recording_started_at, "recording_ended_at": recording_ended_at})
        if response.status_code >= 400:
            raise HTTPException(response.status_code, response.text)
        return response.json()
    except httpx.HTTPError as error:
        raise HTTPException(502, "Нода недоступна") from error


@app.get("/recordings/{cid}", tags=["Аудио"])
def download(cid: str):
    try:
        validator.cid(cid)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    try:
        with httpx.Client(timeout=90) as client:
            response = client.get(f"{NODE_URL}/files/{cid}")
        if response.status_code >= 400:
            raise HTTPException(response.status_code, response.text)
        return Response(response.content, media_type="audio/wav", headers={"Content-Disposition": 'attachment; filename="recording.wav"'})
    except httpx.HTTPError as error:
        raise HTTPException(502, "Нода недоступна") from error
