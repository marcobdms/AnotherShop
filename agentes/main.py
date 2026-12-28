"""Servicio unico "agentes": puente MCP (Muse) + pasarela del CRM (rutina de Claude).

Un solo contenedor, dos aplicaciones intactas. Las rutas no chocan:
  /v1/*  -> pasarela (token AGENT_GATEWAY_TOKEN, rol ai_ops)
  el resto (/mcp, /health, /huella-lectura) -> puente
El puente se importa primero porque al arrancar baja de root al usuario 10001.
"""
from __future__ import annotations

import os


def crear(bridge, gateway):  # type: ignore[no-untyped-def]
    async def app(scope, receive, send):  # type: ignore[no-untyped-def]
        destino = gateway if scope["type"] == "http" and scope["path"].startswith("/v1/") else bridge
        await destino(scope, receive, send)

    return app


if os.getenv("AGENTES_TESTING") == "1":
    app = None
else:
    from bridge_app.main import app as _bridge  # noqa: E402  (baja privilegios al importar)
    from gateway import app as _gateway  # noqa: E402

    app = crear(_bridge, _gateway)
