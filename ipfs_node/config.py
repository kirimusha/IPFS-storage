"""Настройки из окружения. В тестах значения можно передать явно."""
import os


class Settings:
    def __init__(
        self,
        node_id=None,
        node_url=None,
        peer_url=None,
        database_url=None,
        chunk_size=None,
        max_file_size=None,
        probe_interval=None,
        probe_timeout=None,
        suspicion_timeout=None,
    ):
        if node_id is not None:
            self.node_id = node_id
        else:
            self.node_id = os.getenv("NODE_ID", "node-1")

        if node_url is not None:
            self.node_url = node_url
        else:
            self.node_url = os.getenv("NODE_URL", "http://node-1:8000")

        if peer_url is not None:
            self.peer_url = peer_url
        else:
            self.peer_url = os.getenv("IPFS_PEER", "http://node-2:8000")

        if database_url is not None:
            self.database_url = database_url
        else:
            self.database_url = os.getenv("DATABASE_URL", "postgresql://ipfs:ipfs@localhost:5432/ipfs")

        if chunk_size is not None:
            self.chunk_size = int(chunk_size)
        else:
            self.chunk_size = int(os.getenv("CHUNK_SIZE", "65536"))

        if max_file_size is not None:
            self.max_file_size = int(max_file_size)
        else:
            self.max_file_size = int(os.getenv("MAX_FILE_SIZE", "20971520"))

        if probe_interval is not None:
            self.probe_interval = float(probe_interval)
        else:
            self.probe_interval = float(os.getenv("PROBE_INTERVAL", "2"))

        if probe_timeout is not None:
            self.probe_timeout = float(probe_timeout)
        else:
            self.probe_timeout = float(os.getenv("PROBE_TIMEOUT", "1"))

        if suspicion_timeout is not None:
            self.suspicion_timeout = float(suspicion_timeout)
        else:
            self.suspicion_timeout = float(os.getenv("SUSPICION_TIMEOUT", "10"))

        if self.chunk_size <= 0 or self.max_file_size <= 0:
            raise ValueError("Размеры должны быть положительными")
        if min(self.probe_interval, self.probe_timeout, self.suspicion_timeout) <= 0:
            raise ValueError("Таймеры должны быть положительными")
