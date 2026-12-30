"""Webhook de WhatsApp Cloud API y rutas de administracion del bot."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.almacen import Almacen
from app.cerebro import MENSAJE_ESPERA, Cerebro
from app.tienda import Tienda

log = logging.getLogger("bot")
GRAPH = "https://graph.facebook.com/v23.0"
VENTANA = 24 * 3600
LIBERAR = float(os.getenv("BOT_LIBERAR_HORAS", "12")) * 3600  # si nadie la libera, el bot vuelve a atender


def enviar_whatsapp(telefono: str, texto: str) -> None:
    url = f"{GRAPH}/{os.environ['WA_PHONE_NUMBER_ID']}/messages"
    r = httpx.post(url, timeout=15, headers={"Authorization": f"Bearer {os.environ['WA_TOKEN']}"},
                   json={"messaging_product": "whatsapp", "to": telefono, "type": "text",
                         "text": {"body": texto[:4000]}})
    r.raise_for_status()


def firma_valida(cuerpo: bytes, firma: str, secreto: str) -> bool:
    if not secreto:
        return False
    esperada = "sha256=" + hmac.new(secreto.encode(), cuerpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperada.encode(), (firma or "").encode())


class Respuesta(BaseModel):
    telefono: str = Field(min_length=6, max_length=20)
    texto: str = Field(min_length=1, max_length=4000)


class Telefono(BaseModel):
    telefono: str = Field(min_length=6, max_length=20)


class Pausa(BaseModel):
    activa: bool


def crear_app(almacen: Almacen, cerebro: Cerebro, enviar: Callable[[str, str], None] = enviar_whatsapp) -> FastAPI:
    app = FastAPI(title="AnotherShop bot de clientas", docs_url=None, redoc_url=None, openapi_url=None)
    cerrojos: dict[str, threading.Lock] = defaultdict(threading.Lock)

    def exigir(autorizacion: str, *variables: str) -> None:
        dado = autorizacion.removeprefix("Bearer ").encode()
        for variable in variables:
            clave = os.getenv(variable, "")
            if len(clave) >= 24 and hmac.compare_digest(dado, clave.encode()):
                return
        raise HTTPException(401, "no autorizado")

    def mandar(telefono: str, autor: str, texto: str) -> bool:
        try:
            enviar(telefono, texto)
        except Exception as error:  # noqa: BLE001
            log.error("No se pudo enviar: %s", type(error).__name__)
            return False
        almacen.salida(telefono, autor, texto)
        return True

    def pasar(telefono: str, motivo: str, aviso: str = MENSAJE_ESPERA) -> None:
        almacen.esperar(telefono, motivo)
        mandar(telefono, "bot", aviso)
        dueno = os.getenv("WA_AVISAR_A", "")
        if dueno:  # Meta solo lo entrega si ese numero escribio al de la tienda en las ultimas 24 h
            try:
                enviar(dueno, f"Clienta esperando: {motivo[:300]}\nEscribele: https://wa.me/{telefono}")
            except Exception as error:  # noqa: BLE001
                log.warning("No se pudo avisar: %s", type(error).__name__)

    def atender(telefono: str, id_: int, tipo: str) -> None:
        with cerrojos[telefono]:
            conversacion = almacen.conversacion(telefono)
            # Si ya la lleva una persona, o esta en pausa, el bot no habla.
            if almacen.pausado() or not conversacion:
                return
            if conversacion["esperando"]:
                if almacen.segundos_desde_salida(telefono) < LIBERAR:
                    return
                almacen.liberar(telefono)
            # Varios mensajes seguidos se contestan una sola vez, con el ultimo.
            if almacen.hay_mas_nuevo(telefono, id_):
                return
            if tipo != "text":
                pasar(telefono, f"envio un archivo ({tipo})")
                return
            resultado = cerebro.responder(almacen.historial(telefono))
            almacen.consultada(resultado.consultadas)
            if resultado.escalar:
                pasar(telefono, resultado.escalar, resultado.texto)
            elif not mandar(telefono, "bot", resultado.texto):
                almacen.esperar(telefono, "no se pudo enviar la respuesta")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/wa/webhook", response_class=PlainTextResponse)
    def verificar(modo: str = Query("", alias="hub.mode"), token: str = Query("", alias="hub.verify_token"),
                  reto: str = Query("", alias="hub.challenge")) -> str:
        esperado = os.getenv("WA_VERIFY_TOKEN", "")
        if modo != "subscribe" or not esperado or not hmac.compare_digest(token.encode(), esperado.encode()):
            raise HTTPException(403, "token incorrecto")
        return reto

    @app.post("/wa/webhook")
    async def recibir(request: Request, tareas: BackgroundTasks) -> dict[str, bool]:
        cuerpo = await request.body()
        if len(cuerpo) > 256 * 1024 or not firma_valida(
                cuerpo, request.headers.get("x-hub-signature-256", ""), os.getenv("WA_APP_SECRET", "")):
            raise HTTPException(401, "firma no valida")
        permitidos = {n.strip() for n in os.getenv("WA_SOLO_NUMEROS", "").split(",") if n.strip()}
        for entrada in json.loads(cuerpo).get("entry", []):
            for cambio in entrada.get("changes", []):
                valor = cambio.get("value", {})
                if valor.get("metadata", {}).get("phone_number_id") != os.getenv("WA_PHONE_NUMBER_ID"):
                    continue
                nombres = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in valor.get("contacts", [])}
                for m in valor.get("messages", []):
                    telefono, tipo = str(m.get("from", "")), str(m.get("type", ""))
                    if not telefono or tipo == "reaction" or (permitidos and telefono not in permitidos):
                        continue
                    texto = m.get("text", {}).get("body", "") if tipo == "text" else f"[{tipo}]"
                    id_ = almacen.entrada(str(m.get("id")), telefono, nombres.get(telefono, ""), texto[:2000])
                    if id_:
                        tareas.add_task(atender, telefono, id_, tipo)
        return {"ok": True}

    # ------------------------------------------------------------ administracion
    @app.get("/admin/resumen")
    def resumen(horas: int = Query(24, ge=1, le=720), authorization: str = Header("")) -> dict[str, Any]:
        exigir(authorization, "BOT_ADMIN_TOKEN", "BOT_REPORT_TOKEN")
        return almacen.resumen(horas)

    @app.get("/admin/pendientes")
    def pendientes(authorization: str = Header("")) -> list[dict[str, Any]]:
        exigir(authorization, "BOT_ADMIN_TOKEN")
        return almacen.pendientes()

    @app.get("/admin/conversacion")
    def conversacion(telefono: str, authorization: str = Header("")) -> list[dict[str, Any]]:
        exigir(authorization, "BOT_ADMIN_TOKEN")
        return almacen.mensajes(telefono)

    @app.post("/admin/responder")
    def responder(datos: Respuesta, authorization: str = Header("")) -> dict[str, bool]:
        exigir(authorization, "BOT_ADMIN_TOKEN")
        ultimos = [m for m in almacen.mensajes(datos.telefono) if m["autor"] == "clienta"]
        if not ultimos or time.time() - ultimos[-1]["creado"] > VENTANA:
            raise HTTPException(409, "pasaron mas de 24 h desde su ultimo mensaje")
        if not mandar(datos.telefono, "persona", datos.texto):
            raise HTTPException(502, "WhatsApp rechazo el envio")
        return {"ok": True}

    @app.post("/admin/liberar")
    def liberar(datos: Telefono, authorization: str = Header("")) -> dict[str, bool]:
        exigir(authorization, "BOT_ADMIN_TOKEN")
        almacen.liberar(datos.telefono)
        return {"ok": True}

    @app.post("/admin/pausa")
    def pausa(datos: Pausa, authorization: str = Header("")) -> dict[str, bool]:
        exigir(authorization, "BOT_ADMIN_TOKEN")
        almacen.pausar(datos.activa)
        return {"en_pausa": datos.activa}

    return app


def leer_ficha() -> str:
    ruta = Path(os.getenv("BOT_FICHA", "/data/ficha.md"))
    if not ruta.is_file():
        log.warning("No hay ficha en %s: el bot pasara las dudas de entregas y horarios", ruta)
        return "(sin ficha: de entregas, horarios, apartados y cambios no sabes nada)"
    return ruta.read_text(encoding="utf-8")[:12000]


def desde_entorno() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    almacen = Almacen(os.getenv("BOT_DB", "/data/bot.db"))
    return crear_app(almacen, Cerebro(Tienda(), leer_ficha()))
