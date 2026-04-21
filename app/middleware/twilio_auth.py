"""
Validates every inbound Twilio request using HMAC-SHA1 signature.

The previous implementation used str.split("=") to parse the form body, which
breaks on URL-encoded values that contain literal "=" characters (e.g. base64
tokens). urllib.parse.parse_qs handles these correctly.
"""
from urllib.parse import parse_qs, unquote_plus
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from twilio.request_validator import RequestValidator
from app.config import get_settings

settings = get_settings()
_validator = RequestValidator(settings.twilio_auth_token)

_WEBHOOK_PATH = "/webhook"
_EXEMPT_PATHS = {"/health"}


class TwilioSignatureMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in _EXEMPT_PATHS:
            return await call_next(request)

        # Skip validation in development so local testing doesn't require ngrok
        if settings.app_env == "development":
            return await call_next(request)

        if request.url.path == _WEBHOOK_PATH:
            # Starlette caches request.body() after the first read, so reading
            # it here does NOT consume it for the downstream route handler.
            raw_body = await request.body()

            # parse_qs handles values that contain "=" (base64, etc.)
            # keep_blank_values=True preserves empty fields Twilio sometimes sends
            parsed = parse_qs(raw_body.decode("utf-8"), keep_blank_values=True)
            # parse_qs returns lists; Twilio validator expects single values
            form_params = {k: v[0] for k, v in parsed.items()}

            signature = request.headers.get("X-Twilio-Signature", "")

            # Must use the full public URL Twilio called, including https scheme.
            # Behind a proxy, use the forwarded host header.
            host = request.headers.get("X-Forwarded-Host") or request.headers.get("host", "")
            scheme = request.headers.get("X-Forwarded-Proto", "https")
            url = f"{scheme}://{host}{request.url.path}"

            if not _validator.validate(url, form_params, signature):
                return Response("Forbidden", status_code=403)

        return await call_next(request)
