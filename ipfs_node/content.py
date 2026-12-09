import hashlib
import json


def calculate_cid(data):
    """
    Вычисляет CID (Content Identifier) для данных в байтах.

    обрабатывает все переданные байты алгоритмом SHA-256 (хешируем данные) и создаёт объект с результатом вычисления.
    .hexdigest() представляет этот результат строкой из 64 шестнадцатеричных символов - цифр 0–9 и букв a–f
    """
    sha256_hash = hashlib.sha256(data).hexdigest() 
    cid = f"sha256:{sha256_hash}"
    #TODO валидация
    return cid


def split_chunks(data, chunk_size):
    """
    Разбивает данные в байтах на чанки указанного размера и возвращает список чанков.ƒ
    """
    return [data[i:i + chunk_size] for i in range(0, len(data), chunk_size)]


def create_manifest(chunks):
    """
    Создаёт манифест с размером файла и CID чанков.
    """
    manifest = {
        "size": sum(len(chunk) for chunk in chunks),
        "chunks": [calculate_cid(chunk) for chunk in chunks],
    }
    return manifest


def serialize_manifest(manifest):
    """
    Преобразует манифест в байты json
    """

    return json.dumps(manifest,
                      sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


chunks = split_chunks(b"abcdefghij", 4)
manifest = create_manifest(chunks)
manifest_bytes = serialize_manifest(manifest)
manifest_cid = calculate_cid(manifest_bytes)

print(manifest_bytes)
print(manifest_cid)