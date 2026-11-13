"""The edge uplink against a real running server: offline buffering, retry, compression, de-duplication."""
import socket
import threading
import time

import pytest
import uvicorn

import uplink
from server import db


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(cond, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


def test_buffers_while_server_is_down_then_delivers_everything_once(tmp_path, monkeypatch):
    db.init()
    key = db.create_device("uplink-test")
    port = free_port()
    monkeypatch.setattr(uplink, "SERVER_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setattr(uplink, "DEVICE_ID", "uplink-test")
    monkeypatch.setattr(uplink, "API_KEY", key)
    monkeypatch.setattr(uplink, "QUEUE_PATH", str(tmp_path / "queue.db"))
    monkeypatch.setattr(uplink, "SEND_INTERVAL", 0.2)
    monkeypatch.setattr(uplink, "MAX_BACKOFF", 0.5)
    monkeypatch.setattr(uplink, "TIMEOUT", 2)

    uplink.start()
    try:
        for i in range(120):                       # more than one batch of 50, and big enough to be gzipped
            uplink.put("events", "check_abandoned", {"session": f"s{i}", "check_seconds": 1.0, "last_issue": ["gloves 1/2"]})
        uplink.put("health", "heartbeat", {"proc_fps": 21.5, "queue_backlog": {}})
        assert wait_for(lambda: uplink.status()["send_failures"] >= 1), "should notice the server is down"
        assert sum(uplink.backlog().values()) == 121          # nothing lost, nothing blocked

        server = uvicorn.Server(uvicorn.Config("server.main:app", host="127.0.0.1", port=port, log_config=None))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            assert wait_for(lambda: sum(uplink.backlog().values()) == 0), "queue should drain once the server is up"
            total, _ = db.query_events(1, device_id="uplink-test")
            assert total == 120
            assert db.latest_heartbeat("uplink-test")["data"]["proc_fps"] == 21.5
            st = uplink.status()
            assert st["send_failures"] == 0 and st["last_send_ok_age_s"] < 5
            assert abs(st["clock_skew_s"]) < 2
        finally:
            server.should_exit = True
            thread.join(timeout=10)
    finally:
        uplink.stop()
        uplink._db.close()
        uplink._db = None


def test_rejected_credentials_keep_data_queued(tmp_path, monkeypatch):
    db.init()
    db.create_device("uplink-badkey")
    port = free_port()
    monkeypatch.setattr(uplink, "SERVER_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setattr(uplink, "DEVICE_ID", "uplink-badkey")
    monkeypatch.setattr(uplink, "API_KEY", "not-the-real-key")
    monkeypatch.setattr(uplink, "QUEUE_PATH", str(tmp_path / "queue2.db"))
    monkeypatch.setattr(uplink, "SEND_INTERVAL", 0.2)
    monkeypatch.setattr(uplink, "MAX_BACKOFF", 0.5)
    server = uvicorn.Server(uvicorn.Config("server.main:app", host="127.0.0.1", port=port, log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    assert wait_for(lambda: server.started)
    uplink.start()
    try:
        uplink.put("events", "check_started", {"session": "x"})
        assert wait_for(lambda: uplink.status()["send_failures"] >= 2)
        assert uplink.backlog() == {"events": 1}               # kept for when the key is fixed
        assert db.query_events(10, device_id="uplink-badkey")[0] == 0
    finally:
        uplink.stop()
        uplink._db.close()
        uplink._db = None
        server.should_exit = True
        thread.join(timeout=10)
