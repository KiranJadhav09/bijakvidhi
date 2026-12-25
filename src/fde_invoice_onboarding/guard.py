"""One layer around the whole web service: size limit, safe error messages, browser rules."""

import json
import logging
import traceback
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import JSONResponse

from .reader import MAX_BYTES

log = logging.getLogger("bijakvidhi")
HEADERS = [
    (b"x-content-type-options", b"nosniff"),  # never run an answer as a script
    (b"referrer-policy", b"no-referrer"),
    (b"cache-control", b"no-store"),
]
# Pages may use only this service's own files, and may not be shown inside another site.
PAGE_RULES = (
    b"content-security-policy",
    b"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
)


class Guard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size, started = 0, False
        # /docs is the ready-made page of FastAPI and loads its scripts from another site.
        extra = HEADERS if scope["path"] == "/docs" else [*HEADERS, PAGE_RULES]

        async def limited():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MAX_BYTES:
                raise HTTPException(413, "The limit is 5 MB.")
            return message

        async def with_headers(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                message["headers"] = [*message.get("headers", []), *extra]
            await send(message)

        try:
            await self.app(scope, limited, with_headers)
        except Exception as error:
            # The message of an error can hold cell values, so only its type and place are logged.
            place = traceback.extract_tb(error.__traceback__)[-1]
            place = f"{Path(place.filename).name}:{place.lineno}"
            line = {"event": "unexpected error", "type": type(error).__name__, "place": place}
            log.error(json.dumps(line))
            if not started:
                answer = JSONResponse(
                    {"detail": "Something went wrong. Load the file again before you continue."},
                    500,
                )
                await answer(scope, receive, with_headers)
