"""Обмен файлами только по HTTP. У внутренних GET нет рекурсивного поиска."""
import httpx
from .validator import Validator

validator = Validator()


class PeerClient:
    def __init__(self, client):
        self.client = client

    def fetch(self, urls, kind, cid):
        for url in urls:
            try:
                response = self.client.get(f"{url}/{kind}/{cid}")
                response.raise_for_status()
                validator.block(cid, response.content)
                return response.content
            except (httpx.HTTPError, ValueError):
                continue
        return None

    def replicate(self, url, cid, manifest_bytes, blocks):
        # Сначала чанки, потом манифест: подтверждение приходит после сохранения всех данных.
        for block_cid, data in blocks.items():
            response = self.client.put(f"{url}/internal/blocks/{block_cid}", content=data, headers={"Content-Type": "application/octet-stream"})
            response.raise_for_status()
        response = self.client.put(f"{url}/internal/manifests/{cid}", content=manifest_bytes, headers={"Content-Type": "application/octet-stream"})
        response.raise_for_status()
