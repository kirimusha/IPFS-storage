import hashlib
import json
import pytest
from ipfs_node.content import calculate_cid, split_chunks, create_manifest, serialize_manifest, assemble_file


@pytest.mark.parametrize("data,size,expected", [(b"abcdefghij",4,[b"abcd",b"efgh",b"ij"]),(b"abcdefgh",4,[b"abcd",b"efgh"]),(b"",4,[]),(b"ab",4,[b"ab"])])
def test_chunks(data, size, expected):
    assert split_chunks(data, size) == expected


def test_cid_known_value():
    assert calculate_cid(b"hello") == "sha256:2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    assert calculate_cid(b"Hello") != calculate_cid(b"hello")


def test_canonical_json():
    assert serialize_manifest({"size":0,"chunks":[]}) == serialize_manifest({"chunks":[],"size":0})


@pytest.mark.parametrize("data", [b"", b"abcdefghij", b"abcdabcd", bytes(range(256))*1000])
def test_restore(data):
    chunks = split_chunks(data, 4)
    manifest = create_manifest(chunks)
    # Порядок в хранилище не определяет порядок сборки; повторяющийся чанк хранится один раз.
    blocks = {}
    for chunk in reversed(chunks):
        cid = calculate_cid(chunk)
        blocks[cid] = chunk
    assert assemble_file(manifest, blocks) == data
    assert manifest["size"] == len(data)


def test_manifest_changes_with_content():
    a = calculate_cid(serialize_manifest(create_manifest([b"abcd"])))
    b = calculate_cid(serialize_manifest(create_manifest([b"abce"])))
    assert a != b
