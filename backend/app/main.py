"""FastAPI application entrypoint mounting REST API and Twiggy MCP Server at /mcp."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import SessionLocal, init_db, seed_data
from app.mcp_server import create_mcp_http_app, mcp_server
from app.routers import auth, chat, commerce, group
from app.services.simulator import order_simulator_loop

mcp_http_app = create_mcp_http_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_data(db)

    stop_event = asyncio.Event()
    sim_task = asyncio.create_task(order_simulator_loop(stop_event))
    try:
        async with mcp_server.session_manager.run():
            yield
    finally:
        stop_event.set()
        sim_task.cancel()
        try:
            await sim_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Twiggy Genie API & MCP Server",
    version="1.0.0",
    description="Twiggy food delivery commerce backend, remote Streamable HTTP MCP server (/mcp), and Genie AI agent.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "twiggy-genie"}


app.include_router(auth.router)
app.include_router(commerce.router)
app.include_router(group.router)
app.include_router(chat.router)

# Mount the MCP Streamable HTTP Starlette app at root so /mcp handles requests with zero redirect.
app.mount("/", mcp_http_app)
