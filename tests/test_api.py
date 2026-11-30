import errno
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


API_PATH = Path(__file__).parents[1] / "micro" / "api.py"


def load_api_module(monkeypatch, requests):
    monkeypatch.setitem(sys.modules, "urequests", requests)
    spec = importlib.util.spec_from_file_location("test_micro_api", API_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Response:
    def __init__(self, status_code=200, text="ok"):
        self.status_code = status_code
        self.text = text
        self.closed = False

    def close(self):
        self.closed = True


def test_api_get_uses_headers_timeout_and_closes_response(monkeypatch):
    response = Response(202, '{"ready": true}')
    calls = []
    requests = SimpleNamespace(
        get=lambda *args, **kwargs: calls.append((args, kwargs)) or response
    )
    api_module = load_api_module(monkeypatch, requests)
    api = api_module.API("secret", "https://bambuddy/api/v1/", 5)

    result = api.api_get("printers/7/status", {"X-Test": "yes"})

    assert result == (202, '{"ready": true}')
    assert calls == [(("https://bambuddy/api/v1/printers/7/status",), {
        "headers": {"X-API-Key": "secret", "X-Test": "yes"},
        "timeout": 5,
    })]
    assert response.closed is True


def test_api_post_sends_json_and_closes_response(monkeypatch):
    response = Response(201, "created")
    calls = []
    requests = SimpleNamespace(
        post=lambda *args, **kwargs: calls.append((args, kwargs)) or response
    )
    api_module = load_api_module(monkeypatch, requests)
    api = api_module.API("secret", "https://bambuddy/api/v1")
    payload = {"printer_id": 7}

    result = api.api_post("printers/7/clear-plate", payload)

    assert result == (201, "created")
    assert calls[0][0] == ("https://bambuddy/api/v1/printers/7/clear-plate",)
    assert calls[0][1]["json"] == payload
    assert calls[0][1]["headers"] == {
        "X-API-Key": "secret",
        "Content-Type": "application/json",
    }
    assert response.closed is True


def test_api_urls_preserve_absolute_links_and_normalize_relative_paths(monkeypatch):
    api_module = load_api_module(monkeypatch, SimpleNamespace())
    api = api_module.API("key", "http://bambuddy/api/v1/")

    assert api.api_url("/printers") == "http://bambuddy/api/v1/printers"
    assert api.api_url("https://other.example/status") == (
        "https://other.example/status"
    )


class FakeSocket:
    def __init__(self, response, sent):
        self.response = [response[i:i + 7] for i in range(0, len(response), 7)]
        self.sent = sent
        self.closed = False

    def settimeout(self, timeout):
        self.sent.append(("timeout", timeout))

    def connect(self, addr):
        self.sent.append(("connect", addr))

    def sendall(self, data):
        self.sent.append(("data", data))

    def recv(self, size):
        return self.response.pop(0) if self.response else b""

    def close(self):
        self.closed = True


def test_plain_http_uses_recv_only_client(monkeypatch):
    sent = []
    api_module = load_api_module(monkeypatch, SimpleNamespace())
    sock = FakeSocket(b"HTTP/1.1 200 OK\r\nX: y\r\n\r\n{\"ok\": true}", sent)
    monkeypatch.setattr(api_module.socket, "getaddrinfo",
                        lambda host, port, *a: [(0, 0, 0, "", (host, port))])
    monkeypatch.setattr(api_module.socket, "socket", lambda *a: sock)
    api = api_module.API("secret", "http://bambuddy.home:8000/api/v1", 3)

    assert api.api_post("printers/1/clear-plate", {"a": 1}) == (200, '{"ok": true}')
    request = sent[2][1]
    assert sent[:2] == [("timeout", 3), ("connect", ("bambuddy.home", 8000))]
    assert request.startswith(b"POST /api/v1/printers/1/clear-plate HTTP/1.0\r\n")
    assert b"Host: bambuddy.home\r\n" in request
    assert b"X-API-Key: secret\r\n" in request
    assert b"Content-Length: 8\r\n" in request
    assert request.endswith(b'\r\n\r\n{"a": 1}')
    assert sock.closed is True


def _frame(op, payload, fin=True):
    head = bytes([(0x80 if fin else 0) | op])
    if len(payload) < 126:
        return head + bytes([len(payload)]) + payload
    return head + bytes([126]) + len(payload).to_bytes(2, "big") + payload


class StreamSocket:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sent = []

    def recv(self, size):
        if self.chunks:
            chunk = self.chunks.pop(0)
            if isinstance(chunk, Exception):
                raise chunk
            return chunk
        raise OSError(errno.EAGAIN)

    def sendall(self, data):
        self.sent.append(data)

    def settimeout(self, timeout):
        pass

    def close(self):
        pass


def load_stream_module(monkeypatch):
    api_module = load_api_module(monkeypatch, SimpleNamespace())
    monkeypatch.setattr(api_module.time, "ticks_ms", lambda: 1000, raising=False)
    monkeypatch.setattr(api_module.time, "ticks_diff", lambda a, b: a - b, raising=False)
    return api_module


def test_status_stream_returns_newest_own_status_and_answers_pings(monkeypatch):
    api_module = load_stream_module(monkeypatch)
    stream = api_module.StatusStream("http://bambuddy.home:8000/api/v1", "k", 1)
    other = b'{"type": "printer_status", "printer_id": 2, "data": {"state": "X"}}'
    first = b'{"type": "printer_status", "printer_id": 1, "data": {"state": "A"}}'
    big = (b'{"type": "printer_status", "printer_id": 1, "data": {"state": "B", "pad": "'
           + b"x" * 300 + b'"}}')
    data = _frame(1, other) + _frame(9, b"ping") + _frame(1, first) + _frame(1, big)
    stream.sock = StreamSocket([data[:50], data[50:]])
    stream.last_frame_ms = 0

    status = stream.poll()

    assert status["state"] == "B"
    assert stream.sock.sent == [bytes([0x8A, 0x84]) + b"\0\0\0\0" + b"ping"]
    assert (stream.host, stream.port, stream.prefix) == ("bambuddy.home", 8000, "api/v1")


def test_status_stream_joins_fragments_and_handles_close(monkeypatch):
    api_module = load_stream_module(monkeypatch)
    stream = api_module.StatusStream("http://bambuddy/api/v1", "k", 1)
    message = b'{"type": "printer_status", "printer_id": 1, "data": {"state": "C"}}'
    stream.sock = StreamSocket([_frame(1, message[:20], fin=False) + _frame(0, message[20:])])
    assert stream.poll() == {"state": "C"}

    stream.sock = StreamSocket([_frame(8, b"\x03\xe8bye")])
    with pytest.raises(OSError, match="close frame"):
        stream.poll()
    assert stream.sock is None

    stream.sock = StreamSocket([b""])
    with pytest.raises(OSError, match="closed by server"):
        stream.poll()
    assert stream.sock is None

    stream.sock = StreamSocket([OSError(104)])
    with pytest.raises(OSError):
        stream.poll()
    assert stream.sock is None

    stream.sock = StreamSocket([OSError(api_module.errno.EAGAIN)])
    assert stream.poll() is None
    assert stream.sock is not None


def test_dns_failure_falls_back_to_last_good_address(monkeypatch):
    api_module = load_api_module(monkeypatch, SimpleNamespace())
    answers = [[(0, 0, 0, "", ("192.168.1.150", 8000))], OSError(-202)]

    def getaddrinfo(host, port, *args):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(api_module.socket, "getaddrinfo", getaddrinfo)
    assert api_module._resolve("bambuddy.home", 8000) == ("192.168.1.150", 8000)
    assert api_module._resolve("bambuddy.home", 8000) == ("192.168.1.150", 8000)

    monkeypatch.setattr(api_module.socket, "getaddrinfo",
                        lambda *a: (_ for _ in ()).throw(OSError(-202)))
    with pytest.raises(OSError):
        api_module._resolve("unknown.home", 8000)
