"""Сценарии приложения: соединяют обработку байтов, базу и напарников."""
import json
import logging
import httpx
from .content import calculate_cid, split_chunks, create_manifest, serialize_manifest, assemble_file
from .validator import Validator

validator = Validator()

log = logging.getLogger(__name__)


class ReplicationError(Exception):
    pass


class FileService:
    def __init__(self, settings, storage, peers, membership):
        self.settings = settings
        self.storage = storage
        self.peers = peers
        self.membership = membership

    def upload(self, data, start=None, end=None):
        validator.recording(start, end)
        chunks = split_chunks(data, self.settings.chunk_size)
        blocks = {}
        for chunk in chunks:
            block_cid = calculate_cid(chunk)
            blocks[block_cid] = chunk
        manifest = create_manifest(chunks, start, end)
        manifest_bytes = serialize_manifest(manifest)
        cid = calculate_cid(manifest_bytes)
        for block_cid, chunk in blocks.items():
            self.storage.put_block(block_cid, chunk)
        self.storage.put_manifest(cid, manifest_bytes)
        replicas = []
        for url in self.membership.peer_urls():
            try:
                self.peers.replicate(url, cid, manifest_bytes, blocks)
                replicas.append(url)
            except (httpx.HTTPError, ValueError):
                log.warning("Не удалось записать реплику на %s", url)
        if not replicas:
            raise ReplicationError("Файл сохранён локально, но напарник не подтвердил копию. Повторите загрузку после восстановления связи.")
        return {"cid": cid, "size": len(data), "replicas": replicas}

    def manifest(self, cid):
        validator.cid(cid)
        raw = self.storage.get_manifest(cid)
        if raw is None:
            raw = self.peers.fetch(self.membership.peer_urls(), "manifests", cid)
            if raw is None:
                raise FileNotFoundError("Манифест не найден ни локально, ни у доступных напарников")
            validator.block(cid, raw)
            validator.manifest(json.loads(raw))
            self.storage.put_manifest(cid, raw)
        validator.block(cid, raw)
        value = json.loads(raw)
        validator.manifest(value)
        return value

    def download(self, cid):
        manifest = self.manifest(cid)
        blocks = {}
        for block_cid in manifest["chunks"]:
            if block_cid in blocks:
                continue
            data = self.storage.get_block(block_cid)
            if data is None:
                data = self.peers.fetch(self.membership.peer_urls(), "blocks", block_cid)
                if data is None:
                    raise FileNotFoundError(f"Чанк {block_cid} не найден у доступных напарников")
                validator.block(block_cid, data)
                self.storage.put_block(block_cid, data)
            validator.block(block_cid, data)
            blocks[block_cid] = data
        result = assemble_file(manifest, blocks)
        if len(result) != manifest["size"]:
            raise ValueError("Размер восстановленного файла не совпал с манифестом")
        return result
