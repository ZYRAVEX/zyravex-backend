"""Bound request bodies before multipart parsing."""

from starlette.responses import JSONResponse


class RequestBodyLimits:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return

        path = scope["path"]
        headers = dict(scope["headers"])
        multipart = headers.get(b"content-type", b"").lower().startswith(b"multipart/form-data")
        if path.endswith("/consumer/dashboard/recordings"):
            limit = 26 * 1024 * 1024
        elif path.endswith("/catalog") or path.endswith("/devices/with-images"):
            limit = 32 * 1024 * 1024
        elif multipart:
            limit = 6 * 1024 * 1024
        else:
            limit = 64 * 1024

        value = headers.get(b"content-length")
        if value is not None:
            try:
                if not value.isdigit():
                    raise ValueError
                length = int(value)
            except ValueError:
                await JSONResponse({"detail": "Invalid Content-Length."}, 400)(scope, receive, send)
                return
            if length > limit:
                await JSONResponse({"detail": "Request body exceeds the upload limit."}, 413)(scope, receive, send)
                return

        # Read into a bounded spool first, so route side effects cannot occur
        # before validating the complete body, including chunked requests.
        from tempfile import SpooledTemporaryFile

        with SpooledTemporaryFile(max_size=256 * 1024) as spool:
            size = 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > limit:
                    await JSONResponse({"detail": "Request body exceeds the upload limit."}, 413)(scope, receive, send)
                    return
                spool.write(chunk)
                if not message.get("more_body", False):
                    break
            spool.seek(0)
            remaining = size
            completed = False

            async def replay():
                nonlocal remaining, completed
                if completed:
                    return await receive()
                chunk = spool.read(64 * 1024)
                remaining -= len(chunk)
                completed = remaining == 0
                return {"type": "http.request", "body": chunk, "more_body": not completed}

            await self.app(scope, replay, send)
