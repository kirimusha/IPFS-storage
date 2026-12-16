import time
import httpx
from ipfs_node.membership import Membership
from ipfs_node.config import Settings


def record(node_id="node-2", incarnation=1, status="alive"):
    return {"node_id":node_id,"url":f"http://{node_id}:8000","incarnation":incarnation,"status":status}


def test_state_transitions_and_stale_gossip():
    membership = Membership(Settings(), None)
    membership.merge([record()])
    membership.merge([record(status="suspect")])
    membership.suspected_at["node-2"] = time.monotonic() - 11
    membership.expire_suspicions()
    assert membership.members["node-2"]["status"] == "dead"
    membership.merge([record()])
    assert membership.members["node-2"]["status"] == "dead"
    membership.merge([record(incarnation=2)])
    assert membership.members["node-2"]["status"] == "alive"


def test_ack_clears_suspicion():
    membership = Membership(Settings(), None)
    membership.merge([record(status="suspect")])
    membership.merge([record(incarnation=2)])
    assert "node-2" not in membership.suspected_at


def test_self_refutes_suspicion():
    membership = Membership(Settings(), None)
    own = membership.members["node-1"].copy()
    membership.merge([{**own, "status":"suspect"}])
    assert membership.members["node-1"]["status"] == "alive"
    assert membership.members["node-1"]["incarnation"] > own["incarnation"]


def test_indirect_probe_succeeds_when_direct_path_fails():
    def scenario():
        paths = []
        def handler(request):
            paths.append(str(request.url))
            if request.url.host == "node-2":
                raise httpx.ConnectError("direct path failed", request=request)
            return httpx.Response(200, json=record(incarnation=2))
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            membership = Membership(Settings(), client)
            membership.merge([record(),record("node-3")])
            membership.probe(record())
            assert membership.members["node-2"]["status"] == "alive"
            indirect_request_sent = False
            for path in paths:
                if "ping-req" in path:
                    indirect_request_sent = True
                    break
            assert indirect_request_sent
    scenario()


def test_no_ack_marks_suspect():
    def scenario():
        def handler(request):
            raise httpx.ConnectError("offline", request=request)
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            membership = Membership(Settings(), client)
            membership.merge([record()])
            membership.probe(record())
            assert membership.members["node-2"]["status"] == "suspect"
    scenario()
