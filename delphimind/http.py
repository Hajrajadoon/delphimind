"""Tiny dependency-free HTTP layer (urllib) with multipart support."""
from __future__ import annotations

import json
import mimetypes
import uuid
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


class NetworkError(Exception):
    """The request could not be completed (DNS, TLS, timeout, reset)."""


@dataclass
class HttpResponse:
    status: int
    headers: dict
    body: bytes

    def header(self, name: str, default: str | None = None) -> str | None:
        return self.headers.get(name.lower(), default)

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self):
        if not self.body:
            return None
        try:
            return json.loads(self.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None

    @property
    def is_html(self) -> bool:
        ct = (self.header("content-type") or "").lower()
        return "text/html" in ct or self.text.lstrip()[:15].lower().startswith(("<!doctype", "<html"))


def request(method: str, url: str, headers: dict | None = None,
            body: bytes | None = None, timeout: float = 60.0) -> HttpResponse:
    """Perform an HTTP request. HTTP error statuses are returned, not raised."""
    req = urllib.request.Request(url, data=body, method=method.upper())
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return HttpResponse(resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read())
    except urllib.error.HTTPError as e:
        try:
            data = e.read()
        except Exception:  # pragma: no cover
            data = b""
        hdrs = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
        return HttpResponse(e.code, hdrs, data)
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise NetworkError(f"{method} {url}: {e}") from e


def encode_multipart(fields: list[tuple[str, str]],
                     files: list[str | Path] | None = None,
                     file_field: str = "files") -> tuple[bytes, str]:
    """Encode text fields and files as multipart/form-data."""
    boundary = "----delphimind" + uuid.uuid4().hex
    out = bytearray()
    for name, value in fields:
        out += f"--{boundary}\r\n".encode()
        out += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        out += str(value).encode("utf-8") + b"\r\n"
    for f in files or []:
        p = Path(f)
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        safe_name = p.name.replace('"', "")
        out += f"--{boundary}\r\n".encode()
        out += (f'Content-Disposition: form-data; name="{file_field}"; '
                f'filename="{safe_name}"\r\n').encode()
        out += f"Content-Type: {ctype}\r\n\r\n".encode()
        out += p.read_bytes() + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"
