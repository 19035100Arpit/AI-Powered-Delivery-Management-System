"""FastAPI application entry point.

Thin on purpose: CORS + router registration + a health endpoint.
All business logic lives in app/services/.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import admin, agent, auth, ai, orders
from .services.status import InvalidTransition

app = FastAPI(title="Delivery Management System", version="0.1.0")

# The browser talks only to the Next.js origin (same-origin via the /api
# rewrite), but during direct development against :8000 we allow the
# frontend origin with credentials so the auth cookie can flow.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe used by deploys and the frontend rewrite check."""
    return {"status": "ok"}


# Invalid status transitions are business-rule violations -> HTTP 400.
# Registered once here so every router gets the same mapping for free.
@app.exception_handler(InvalidTransition)
def invalid_transition_handler(request, exc: InvalidTransition):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=400, content={"detail": str(exc)})


# Auth is mounted first; orders/agent/admin/ai routers are added in later phases.
app.include_router(auth.router)
app.include_router(orders.router)
app.include_router(agent.router)
app.include_router(admin.router)
app.include_router(ai.router)
