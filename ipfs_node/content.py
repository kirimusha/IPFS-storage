"""Обработка байтов: чанки, CID, манифест и восстановление файла."""
import hashlib
import json


def calculate_cid(data):
    sha256_hash = hashlib.sha256(data).hexdigest()
    cid = f"sha256:{sha256_hash}"
    return cid


def split_chunks(data, chunk_size):
    chunks = []
    for start in range(0, len(data), chunk_size):
        chunk = data[start:start + chunk_size]
        chunks.append(chunk)
    return chunks


def create_manifest(chunks, recording_started_at=None, recording_ended_at=None):
    size = 0
    chunk_cids = []
    for chunk in chunks:
        size += len(chunk)
        cid = calculate_cid(chunk)
        chunk_cids.append(cid)

    manifest = {
        "size": size,
        "chunks": chunk_cids,
    }
    if recording_started_at is not None:
        manifest["recording_started_at"] = recording_started_at
        manifest["recording_ended_at"] = recording_ended_at
    return manifest


def serialize_manifest(manifest):
    json_text = json.dumps(manifest, sort_keys=True, separators=(",", ":"))
    manifest_bytes = json_text.encode("utf-8")
    return manifest_bytes


def assemble_file(manifest, blocks):
    chunks = []
    for cid in manifest["chunks"]:
        chunk = blocks[cid]
        chunks.append(chunk)

    file_bytes = b"".join(chunks)
    return file_bytes
