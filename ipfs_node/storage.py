"""У каждой ноды своя PostgreSQL. В обеих таблицах CID — первичный ключ."""
import psycopg


class Storage:
    def __init__(self, database_url):
        self.database_url = database_url

    def initialize(self):
        with psycopg.connect(self.database_url) as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS blocks (cid TEXT PRIMARY KEY, data BYTEA NOT NULL)")
            connection.execute("CREATE TABLE IF NOT EXISTS manifests (cid TEXT PRIMARY KEY, data BYTEA NOT NULL)")

    def _get(self, table, cid):
        # table приходит только из методов ниже, не из HTTP-запроса.
        with psycopg.connect(self.database_url) as connection:
            cursor = connection.execute(f"SELECT data FROM {table} WHERE cid = %s", (cid,))
            row = cursor.fetchone()
            if row is None:
                return None
            return bytes(row[0])

    def _put(self, table, cid, data):
        with psycopg.connect(self.database_url) as connection:
            connection.execute(f"INSERT INTO {table} (cid, data) VALUES (%s, %s) ON CONFLICT (cid) DO NOTHING", (cid, data))

    def get_block(self, cid):
        return self._get("blocks", cid)

    def put_block(self, cid, data):
        self._put("blocks", cid, data)

    def get_manifest(self, cid):
        return self._get("manifests", cid)

    def put_manifest(self, cid, data):
        self._put("manifests", cid, data)
