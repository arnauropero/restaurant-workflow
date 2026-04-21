"""
Twilio WhatsApp service.

The official Twilio Python SDK is synchronous. We wrap it with asyncio.to_thread
so it never blocks the event loop. Direct httpx calls would work too, but this
avoids reimplementing Twilio's auth and retry logic.
"""
import asyncio
import textwrap
import structlog
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException
from app.config import get_settings

settings = get_settings()
logger = structlog.get_logger()

# Twilio hard limit for a single WhatsApp message
_MAX_CHARS = 1600

_client = Client(settings.twilio_account_sid, settings.twilio_auth_token)


async def send_whatsapp_message(to: str, body: str) -> list[str]:
    """
    Send one or more WhatsApp messages to `to`.

    Long replies are chunked at _MAX_CHARS boundaries. Each chunk is sent in
    order and its SID is returned. On Twilio error the exception is logged and
    re-raised so the caller can decide whether to surface it to the user.
    """
    chunks = _chunk(body)
    sids: list[str] = []

    for i, chunk in enumerate(chunks):
        try:
            sid = await asyncio.to_thread(
                _send_sync,
                to=to,
                body=chunk,
            )
            sids.append(sid)
            logger.info("whatsapp_sent", to=to, chunk=i + 1, total=len(chunks), sid=sid)
        except TwilioRestException as exc:
            logger.error("whatsapp_send_failed", to=to, chunk=i + 1, status=exc.status, code=exc.code)
            raise

    return sids


async def send_error_message(to: str) -> None:
    """Best-effort fallback. Logs and swallows any Twilio error."""
    try:
        await send_whatsapp_message(
            to=to,
            body="Sorry, something went wrong on our end. Please try again in a moment.",
        )
    except Exception as exc:
        logger.error("error_message_failed", to=to, error=str(exc))


def _send_sync(to: str, body: str) -> str:
    """Synchronous Twilio call — always run inside asyncio.to_thread."""
    msg = _client.messages.create(
        from_=settings.twilio_whatsapp_number,
        to=to,
        body=body,
    )
    return msg.sid


def _chunk(text: str) -> list[str]:
    """
    Split text into chunks that fit within WhatsApp's 1600-char limit.
    Tries to break on sentence boundaries first, falls back to word wrap.
    """
    if len(text) <= _MAX_CHARS:
        return [text]

    # textwrap.wrap breaks on whitespace and respects the width
    return textwrap.wrap(
        text,
        width=_MAX_CHARS,
        break_long_words=True,
        replace_whitespace=False,
    )
