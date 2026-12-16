import httpx
import pytest
from ipfs_node.config import Settings
from ipfs_node.content import calculate_cid, create_manifest, serialize_manifest
from ipfs_node.peer import PeerClient
from ipfs_node.service import FileService, ReplicationError


class MemoryStorage:
    def __init__(self):
        self.blocks, self.manifests = {}, {}
    def get_block(self, cid):
        return self.blocks.get(cid)
    def put_block(self, cid, data):
        self.blocks[cid] = data
    def get_manifest(self, cid):
        return self.manifests.get(cid)
    def put_manifest(self, cid, data):
        self.manifests[cid] = data


class Members:
    def peer_urls(self):
        return ["http://node-2:8000"]


def test_missing_manifest_and_block_are_fetched_and_cached():
    def scenario():
        data = b"abcdabcdij"
        chunks = [b"abcd",b"abcd",b"ij"]
        raw = serialize_manifest(create_manifest(chunks))
        cid = calculate_cid(raw)
        blocks = {}
        for chunk in chunks:
            block_cid = calculate_cid(chunk)
            blocks[block_cid] = chunk
        requests = []
        def handler(request):
            requests.append(request.url.path)
            key = request.url.path.rsplit("/",1)[-1]
            if "/manifests/" in request.url.path:
                return httpx.Response(200, content=raw)
            else:
                return httpx.Response(200, content=blocks[key])
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            storage = MemoryStorage()
            service = FileService(Settings(), storage, PeerClient(client), Members())
            assert service.download(cid) == data
            assert storage.manifests[cid] == raw
            count = len(requests)
            assert service.download(cid) == data
            assert len(requests) == count
    scenario()


def test_upload_requires_replica_and_stores_locally():
    def scenario():
        def handler(request):
            return httpx.Response(503)
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            storage = MemoryStorage()
            service = FileService(Settings(), storage, PeerClient(client), Members())
            with pytest.raises(ReplicationError):
                service.upload(b"abc")
            assert len(storage.manifests) == 1
    scenario()


def test_replica_transfers_blocks_before_manifest():
    def scenario():
        paths = []
        def handler(request):
            paths.append(request.url.path)
            return httpx.Response(200)
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            service = FileService(Settings(chunk_size=4), MemoryStorage(), PeerClient(client), Members())
            result = service.upload(b"abcdabcdij")
            assert result["replicas"]
            assert len(paths) == 3
            assert "/manifests/" in paths[-1]
    scenario()
