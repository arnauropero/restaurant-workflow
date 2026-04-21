from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.config import get_settings
from app.db.session import init_db
from app.middleware.twilio_auth import TwilioSignatureMiddleware
from app.middleware.logging import LoggingMiddleware
from app.routes import health, webhook, admin

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="Restaurant Workflow AI",
    version="1.0.0",
    docs_url="/docs" if settings.debug else None,
    lifespan=lifespan,
)

app.add_middleware(LoggingMiddleware)
app.add_middleware(TwilioSignatureMiddleware)

app.include_router(health.router)
app.include_router(webhook.router)
app.include_router(admin.router, prefix="/admin")
