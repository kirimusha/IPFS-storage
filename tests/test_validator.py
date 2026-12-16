import pytest
from ipfs_node.validator import Validator
from ipfs_node.content import calculate_cid

validator = Validator()


@pytest.mark.parametrize("cid", ["../bad", "sha256:ab", "f"*64, None])
def test_reject_invalid_cid(cid):
    with pytest.raises(ValueError):
        validator.cid(cid)


def test_reject_corrupt_block():
    with pytest.raises(ValueError):
        validator.block(calculate_cid(b"abc"), b"abd")


def test_recording_times():
    validator.recording("2026-12-16T01:00:00+03:00", "2026-12-16T01:01:00+03:00")
    with pytest.raises(ValueError):
        validator.recording("2026-12-16T01:01:00+03:00", "2026-12-16T01:00:00+03:00")
    with pytest.raises(ValueError):
        validator.recording("2026-12-16T01:00:00", "2026-12-16T01:01:00")


def test_reject_invalid_manifest():
    with pytest.raises(ValueError):
        validator.manifest({"size": 1, "chunks": []})


def test_member_rejects_non_string_url():
    with pytest.raises(ValueError):
        validator.member({"node_id":"bad","url":[],"incarnation":1,"status":"alive"})
