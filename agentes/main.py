"""Servicio unico "agentes": puente MCP (Muse) + pasarela del CRM + bot de clientas.

Un solo contenedor, tres aplicaciones separadas. Las rutas no chocan:
  /v1/*                      -> pasarela (token AGENT_GATEWAY_TOKEN, rol ai_ops)
  /wa/*, /panel, /admin/*    -> bot de WhatsApp (firma de Meta / BOT_ADMIN_TOKEN)
  el resto (/mcp, /health, /huella-lectura) -> puente
El puente se importa primero porque al arrancar baja de root al usuario 10001.
"""
from __future__ import annotations

import logging
import os


def crear(bridge, gateway, bot=None):  # type: ignore[no-untyped-def]
    async def app(scope, receive, send):  # type: ignore[no-untyped-def]
        destino = bridge
        if scope["type"] == "http":
            ruta = scope["path"]
            if ruta.startswith("/v1/"):
                destino = gateway
            elif bot and (ruta == "/panel" or ruta.startswith(("/wa/", "/admin/"))):
                destino = bot
        await destino(scope, receive, send)

    return app


def cargar_bot():  # type: ignore[no-untyped-def]
    """Si el bot falla al arrancar, el puente y la pasarela siguen funcionando."""
    try:
        from bot_app.main import desde_entorno

        return desde_entorno()
    except Exception:  # noqa: BLE001
        logging.getLogger("agentes").exception("El bot de clientas no arranco")
        return None


def conectar_consultas(bridge, bot):  # type: ignore[no-untyped-def]
    """Deja que Muse mire el stock y los chats en espera a traves del puente."""
    if not bot:
        return
    try:
        from bot_app.consultas import para_muse

        bridge.state.locales.update(para_muse(bot.state.almacen, bot.state.tienda))
    except Exception:  # noqa: BLE001
        logging.getLogger("agentes").exception("No se conectaron las consultas de Muse")


if os.getenv("AGENTES_TESTING") == "1":
    app = None
else:
    from bridge_app.main import app as _bridge  # noqa: E402  (baja privilegios al importar)
    from gateway import app as _gateway  # noqa: E402

    _bot = cargar_bot()
    conectar_consultas(_bridge, _bot)
    app = crear(_bridge, _gateway, _bot)
