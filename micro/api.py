import errno
import json
import socket
import time

import urequests


_ADDRESS_CACHE = {}


def _resolve(host, port):
    """Resolve host, falling back to the last good address when DNS fails."""
    try:
        address = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)[0][-1]
    except OSError:
        address = _ADDRESS_CACHE.get((host, port))
        if address is None:
            raise
        return address
    _ADDRESS_CACHE[(host, port)] = address
    return address


class _Response:
    def __init__(self, status_code, text):
        self.status_code = status_code
        self.text = text

    def close(self):
        pass


def _http(method, url, headers, timeout, payload=None):
    """Plain-HTTP request read with recv() only.

    urequests reads headers with readline(), which holds the interpreter
    lock while waiting and freezes the LED thread for the whole response.
    """
    if not url.startswith("http://"):
        kwargs = {"headers": headers, "timeout": timeout}
        if payload is not None:
            kwargs["json"] = payload
        return getattr(urequests, method.lower())(url, **kwargs)
    host, _, path = url[7:].partition("/")
    host, _, port = host.partition(":")
    body = b"" if payload is None else json.dumps(payload).encode()
    lines = ["{} /{} HTTP/1.0".format(method, path), "Host: " + host]
    lines += ["{}: {}".format(k, v) for k, v in headers.items()]
    if payload is not None:
        lines.append("Content-Length: {}".format(len(body)))
    request = ("\r\n".join(lines) + "\r\n\r\n").encode() + body
    addr = _resolve(host, int(port or 80))
    sock = socket.socket()
    try:
        sock.settimeout(timeout)
        sock.connect(addr)
        sock.sendall(request)
        chunks = []
        while True:
            chunk = sock.recv(1024)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        sock.close()
    head, _, content = b"".join(chunks).partition(b"\r\n\r\n")
    return _Response(int(head.split(None, 2)[1]), content.decode())


class StatusStream:
    """Bambuddy /ws push of printer_status, read without blocking the loop."""

    def __init__(self, base_url, api_key, printer_id):
        rest = base_url.rstrip("/")[7:]
        host_port, _, self.prefix = rest.partition("/")
        self.host, _, port = host_port.partition(":")
        self.port = int(port or 80)
        self.api_key = api_key
        self.printer_id = printer_id
        self.sock = None
        self.buf = b""
        self.frag = b""
        self.last_frame_ms = 0

    def alive(self):
        return self.sock is not None and time.ticks_diff(
            time.ticks_ms(), self.last_frame_ms) < 60000

    def connect(self, timeout=3):
        self.close()
        url = "http://{}:{}/{}/auth/ws-token".format(
            self.host, self.port, self.prefix)
        token = None
        response = _http("POST", url, {"X-API-Key": self.api_key}, timeout, {})
        if response.status_code == 200:
            token = json.loads(response.text).get("token")
        path = "/{}/ws".format(self.prefix) + ("?token=" + token if token else "")
        sock = socket.socket()
        try:
            sock.settimeout(timeout)
            sock.connect(_resolve(self.host, self.port))
            sock.sendall((
                "GET {} HTTP/1.1\r\nHost: {}\r\nUpgrade: websocket\r\n"
                "Connection: Upgrade\r\nSec-WebSocket-Key: YmFtYnV0dG9uLXdzLWtleQ==\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n").format(path, self.host).encode())
            head = b""
            while b"\r\n\r\n" not in head:
                chunk = sock.recv(256)
                if not chunk:
                    raise OSError("websocket handshake closed")
                head += chunk
            head, _, rest = head.partition(b"\r\n\r\n")
            if b" 101 " not in head.split(b"\r\n")[0]:
                raise OSError("websocket refused")
            sock.settimeout(0)
        except Exception:
            sock.close()
            raise
        self.sock = sock
        self.buf = rest
        self.frag = b""
        self.last_frame_ms = time.ticks_ms()

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None

    def poll(self):
        """Return the newest status for our printer, or None."""
        if self.sock is None:
            return None
        while True:
            try:
                chunk = self.sock.recv(1024)
            except OSError as exc:
                if exc.args and exc.args[0] in (errno.EAGAIN, errno.ETIMEDOUT):
                    break
                self.close()
                raise
            if not chunk:
                self.close()
                raise OSError("closed by server")
            self.buf += chunk
        latest = None
        while True:
            frame = self._next_frame()
            if frame is None:
                break
            fin, op, payload = frame
            self.last_frame_ms = time.ticks_ms()
            if op == 9:
                self.sock.settimeout(1)
                self.sock.sendall(bytes([0x8A, 0x80 | len(payload)]) + b"\0\0\0\0" + payload)
                self.sock.settimeout(0)
            elif op == 8:
                self.close()
                raise OSError("close frame {}".format(payload[2:]))
            elif op in (0, 1):
                self.frag += payload
                if fin:
                    text, self.frag = self.frag, b""
                    try:
                        message = json.loads(text)
                    except ValueError:
                        continue
                    if (message.get("type") == "printer_status"
                            and message.get("printer_id") == self.printer_id):
                        latest = message.get("data")
        return latest

    def _next_frame(self):
        buf = self.buf
        if len(buf) < 2:
            return None
        length = buf[1] & 0x7F
        start = 2
        if length == 126:
            if len(buf) < 4:
                return None
            length = int.from_bytes(buf[2:4], "big")
            start = 4
        elif length == 127:
            if len(buf) < 10:
                return None
            length = int.from_bytes(buf[2:10], "big")
            start = 10
        if len(buf) < start + length:
            return None
        self.buf = buf[start + length:]
        return bool(buf[0] & 0x80), buf[0] & 0x0F, buf[start:start + length]


class API:
    def __init__(self, api_key, base_url, request_timeout_seconds=3):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.request_timeout_seconds = request_timeout_seconds

    def api_get(self, path, headers=None):
        response = None
        try:
            response = _http(
                "GET",
                self.api_url(path),
                self.api_headers(headers),
                self.request_timeout_seconds,
            )
            return response.status_code, response.text

        finally:
            if response:
                response.close()

    def api_post(self, path, payload=None, headers=None):
        response = None
        try:
            request_headers = self.api_headers(headers)
            request_headers["Content-Type"] = "application/json"
            response = _http(
                "POST",
                self.api_url(path),
                request_headers,
                self.request_timeout_seconds,
                payload,
            )
            return response.status_code, response.text

        finally:
            if response:
                response.close()

    def api_headers(self, extra_headers=None):
        headers = {
            "X-API-Key": self.api_key,
        }

        if extra_headers:
            headers.update(extra_headers)

        return headers

    def api_url(self, path):
        if path.startswith("http://") or path.startswith("https://"):
            return path

        return self.base_url + "/" + path.lstrip("/")
