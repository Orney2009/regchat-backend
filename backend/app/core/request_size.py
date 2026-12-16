from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_TOO_LARGE_DETAIL = "Requête trop volumineuse."


class MaxBodySizeMiddleware:
    """
    Refuse en 413 les requêtes dont le corps dépasse `max_bytes` sur les chemins
    commençant par `path_prefix`, avant que FastAPI ne lise le multipart et
    ne résolve l'authentification.
    """

    def __init__(self, app: ASGIApp, path_prefix: str, max_bytes: int) -> None:
        self.app = app
        self.path_prefix = path_prefix
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith(self.path_prefix):
            await self.app(scope, receive, send)
            return

        content_length = dict(scope["headers"]).get(b"content-length")
        if content_length is not None and not self._within_limit(content_length):
            response = JSONResponse(status_code=413, content={"detail": _TOO_LARGE_DETAIL})
            await response(scope, receive, send)
            return

        # Content-Length absent (Transfer-Encoding: chunked) ou mensonger : on
        # compte les octets réellement reçus. FastAPI relaie une HTTPException
        # levée pendant la lecture du corps au lieu de la convertir en 400.
        received = 0

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise HTTPException(status_code=413, detail=_TOO_LARGE_DETAIL)
            return message

        await self.app(scope, counting_receive, send)

    def _within_limit(self, content_length: bytes) -> bool:
        try:
            return int(content_length) <= self.max_bytes
        except ValueError:
            return False
