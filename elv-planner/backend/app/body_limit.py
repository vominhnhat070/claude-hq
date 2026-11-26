"""Giới hạn kích thước body theo loại request, và kiểm tra độ sâu JSON (tối đa 50 cấp).

- JSON và các loại khác: API_JSON_MAX_KB (mặc định 2 MB).
- multipart/form-data (tải lên): UPLOAD_MAX_MB, giới hạn riêng.
- Có Content-Length vượt giới hạn: trả 413 ngay, không đọc body.
- Không có Content-Length (chunked): đếm byte khi đọc, vượt thì ném AppError 413 (bộ xử lý lỗi toàn cục
  trả JSON tiếng Việt).
- Mọi body không phải multipart: đọc đủ (đã bị chặn bởi giới hạn), kiểm tra độ sâu, rồi phát lại cho ứng dụng.
  Độ sâu được kiểm tra cho cả text/plain, form, hay body không khai content-type.

Middleware thuần ASGI để không đệm body của tải lên và để chặn trước mọi xử lý.
"""

from __future__ import annotations

import json
import re

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errors import AppError
from app.settings import get_settings

MAX_JSON_DEPTH = 50
TOO_LARGE = "Dữ liệu gửi lên quá lớn."
TOO_DEEP = "Dữ liệu JSON lồng nhau quá sâu (tối đa 50 cấp)."

_STRING = re.compile(rb'"(?:[^"\\]|\\.)*"', re.S)
_BRACKET = re.compile(rb"[\[\]{}]")


def json_depth(raw: bytes) -> int:
    """Độ sâu lồng nhau lớn nhất của [] và {}. Bỏ qua nội dung trong chuỗi (kể cả ngoặc và dấu \\")."""
    stripped = _STRING.sub(b'""', raw)
    depth = 0
    deepest = 0
    for char in _BRACKET.findall(stripped):
        if char in (b"[", b"{"):
            depth += 1
            deepest = max(deepest, depth)
        else:
            depth -= 1
    return deepest


async def _json_reply(send: Send, status: int, message: str) -> None:
    body = json.dumps({"detail": message}, ensure_ascii=False).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
                (b"cache-control", b"no-store"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        content_type = headers.get(b"content-type", b"").decode("latin-1").lower()
        is_upload = content_type.startswith("multipart/")
        limit = settings.upload_max_bytes if is_upload else settings.api_json_max_bytes

        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                too_big = int(declared) > limit
            except ValueError:
                too_big = True
            if too_big:
                await _json_reply(send, 413, TOO_LARGE)
                return

        if not is_upload:
            # Mọi body không phải multipart được đọc đủ (trong giới hạn) để kiểm tra độ sâu JSON.
            await self._buffered_json(scope, receive, send, limit)
            return

        await self.app(scope, self._counting(receive, limit), send)

    async def _buffered_json(self, scope: Scope, receive: Receive, send: Send, limit: int) -> None:
        chunks: list[bytes] = []
        total = 0
        while True:
            message: Message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            total += len(chunk)
            if total > limit:
                await _json_reply(send, 413, TOO_LARGE)
                return
            chunks.append(chunk)
            if not message.get("more_body", False):
                break

        raw = b"".join(chunks)
        if raw and json_depth(raw) > MAX_JSON_DEPTH:
            await _json_reply(send, 422, TOO_DEEP)
            return

        replayed = False

        async def replay() -> Message:
            # Lần đầu trả đúng body đã đệm. Các lần sau chuyển tiếp receive thật: chỉ báo ngắt khi client
            # thật sự ngắt (FileResponse và StreamingResponse dựa vào đó để không dừng giữa chừng).
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": raw, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)

    @staticmethod
    def _counting(receive: Receive, limit: int) -> Receive:
        seen = 0

        async def counting() -> Message:
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise AppError(413, TOO_LARGE)
            return message

        return counting
