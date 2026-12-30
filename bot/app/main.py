"""Webhook de WhatsApp Cloud API y rutas de administracion del bot."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import threading
import time
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from typing import Any, Callable

import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from . import catalogo_meta
from .almacen import Almacen
from .cerebro import MENSAJE_ESPERA, Cerebro
from .tienda import Tienda, TiendaError

log = logging.getLogger("bot")
GRAPH = "https://graph.facebook.com/v23.0"
VENTANA = 24 * 3600
LIBERAR = float(os.getenv("BOT_LIBERAR_HORAS", "12")) * 3600  # si nadie la libera, el bot vuelve a atender
# Se espera a que la clienta termine de escribir: varios mensajes seguidos son una sola respuesta.
ESPERA = float(os.getenv("BOT_ESPERA_SEGUNDOS", "4"))
CON_ARCHIVO = {"image", "document", "audio", "video", "sticker"}
# Lo manda una desconocida: solo se entregan tipos que el navegador no ejecuta.
TIPOS_SEGUROS = {"image/jpeg", "image/png", "image/webp", "application/pdf", "audio/ogg", "audio/mpeg",
                 "audio/mp4", "audio/aac", "audio/amr", "video/mp4", "video/3gpp"}
MAX_ARCHIVO = 20 * 1024 * 1024
PANEL = Path(__file__).with_name("panel.html")
CABECERAS_PANEL = {
    "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                               "connect-src 'self'; img-src blob:; media-src blob:; base-uri 'none'; "
                               "form-action 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
}


def enviar_whatsapp(telefono: str, texto: str) -> None:
    url = f"{GRAPH}/{os.environ['WA_PHONE_NUMBER_ID']}/messages"
    r = httpx.post(url, timeout=15, headers={"Authorization": f"Bearer {os.environ['WA_TOKEN']}"},
                   json={"messaging_product": "whatsapp", "to": telefono, "type": "text",
                         "text": {"body": texto[:4000]}})
    r.raise_for_status()


def a_jpg(datos: bytes, cuadrado: int = 0) -> bytes:
    """WhatsApp solo admite JPEG o PNG, y en la tienda hay fotos AVIF y WebP."""
    from PIL import Image, ImageOps

    with Image.open(BytesIO(datos)) as original:
        imagen = ImageOps.exif_transpose(original).convert("RGBA")
        imagen.thumbnail((1600, 1600))
        lienzo = Image.new("RGB", imagen.size, "white")
        lienzo.paste(imagen, mask=imagen.getchannel("A"))
        if cuadrado:  # el catalogo de Meta quiere 500 px como minimo y recorta lo que no sea cuadrado
            lienzo = ImageOps.pad(lienzo, (cuadrado, cuadrado), color="white")
        salida = BytesIO()
        lienzo.save(salida, "JPEG", quality=85)
        return salida.getvalue()


def enviar_foto_whatsapp(telefono: str, url: str, pie: str) -> None:
    base = f"{GRAPH}/{os.environ['WA_PHONE_NUMBER_ID']}"
    clave = {"Authorization": f"Bearer {os.environ['WA_TOKEN']}"}
    original = descargar_foto(url)
    subida = httpx.post(f"{base}/media", timeout=30, headers=clave, data={"messaging_product": "whatsapp"},
                        files={"file": ("foto.jpg", a_jpg(original), "image/jpeg")})
    subida.raise_for_status()
    r = httpx.post(f"{base}/messages", timeout=15, headers=clave,
                   json={"messaging_product": "whatsapp", "to": telefono, "type": "image",
                         "image": {"id": subida.json()["id"], "caption": pie[:1024]}})
    r.raise_for_status()


def descargar_foto(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ValueError("foto sin https")
    r = httpx.get(url, timeout=20)
    r.raise_for_status()
    return r.content


def bajar_archivo(media_id: str) -> tuple[bytes, str]:
    """Meta da primero una direccion que caduca en 5 minutos; el archivo se pide con la misma clave."""
    clave = {"Authorization": f"Bearer {os.environ['WA_TOKEN']}"}
    r = httpx.get(f"{GRAPH}/{media_id}", timeout=15, headers=clave)
    r.raise_for_status()
    datos = r.json()
    if not str(datos.get("url", "")).startswith("https://") or int(datos.get("file_size", 0)) > MAX_ARCHIVO:
        raise ValueError("archivo no descargable")
    archivo = httpx.get(datos["url"], timeout=30, headers=clave)
    archivo.raise_for_status()
    return archivo.content, str(datos.get("mime_type", ""))


def contenido(mensaje: dict[str, Any]) -> tuple[str, str]:
    """Texto que se guarda de un mensaje y, si trae archivo, su identificador."""
    tipo = str(mensaje.get("type", ""))
    if tipo == "text":
        return mensaje.get("text", {}).get("body", "")[:2000], ""
    adjunto = (mensaje.get(tipo) if tipo in CON_ARCHIVO else None) or {}
    return f"[{tipo}] {adjunto.get('caption', '')}".strip()[:2000], str(adjunto.get("id", ""))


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


def crear_app(almacen: Almacen, cerebro: Cerebro, enviar: Callable[[str, str], None] = enviar_whatsapp,
              bajar: Callable[[str], tuple[bytes, str]] = bajar_archivo,
              enviar_foto: Callable[[str, str, str], None] = enviar_foto_whatsapp,
              tienda: Tienda | None = None, descargar: Callable[[str], bytes] = descargar_foto) -> FastAPI:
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

    def mandar_fotos(telefono: str, fotos: list[dict[str, str]]) -> None:
        for foto in fotos:
            try:
                enviar_foto(telefono, foto["url"], foto["pie"])
            except Exception as error:  # noqa: BLE001
                log.error("No se pudo enviar una foto: %s", type(error).__name__)
                pasar(telefono, "no se pudo enviar una foto")
                return
            almacen.salida(telefono, "bot", f"📷 Foto enviada: {foto['pie']}")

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
            adjunto = tipo if tipo != "text" else almacen.adjunto_sin_contestar(telefono)
            if adjunto:
                pasar(telefono, f"envio un archivo ({adjunto})")
                return
            resultado = cerebro.responder(almacen.historial(telefono))
            almacen.consultada(resultado.consultadas)
            # Mientras se redactaba pudo entrar una persona, pausarse el bot o llegar otro
            # mensaje (entonces contesta el turno de ese, con todo junto).
            if (almacen.pausado() or almacen.conversacion(telefono)["esperando"]
                    or almacen.hay_mas_nuevo(telefono, id_)):
                return
            if resultado.escalar:
                pasar(telefono, resultado.escalar, resultado.texto)
            elif not mandar(telefono, "bot", resultado.texto):
                almacen.esperar(telefono, "no se pudo enviar la respuesta")
            else:
                mandar_fotos(telefono, resultado.fotos)

    async def atender_cuando_termine(telefono: str, id_: int, tipo: str) -> None:
        await asyncio.sleep(ESPERA)
        # Si ya escribio otra cosa, se encarga la tarea de ese mensaje (y la cuenta vuelve a empezar).
        if not almacen.hay_mas_nuevo(telefono, id_):
            await run_in_threadpool(atender, telefono, id_, tipo)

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
        nuevos: dict[str, tuple[int, str]] = {}  # el ultimo mensaje de cada telefono
        for entrada in json.loads(cuerpo).get("entry", []):
            for cambio in entrada.get("changes", []):
                valor = cambio.get("value", {})
                if valor.get("metadata", {}).get("phone_number_id") != os.getenv("WA_PHONE_NUMBER_ID"):
                    continue
                nombres = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in valor.get("contacts", [])}
                # Coexistencia: lo que se envia desde la app de WhatsApp Business (campo smb_message_echoes).
                for eco in valor.get("message_echoes", []):
                    telefono, tipo = str(eco.get("to", "")), str(eco.get("type", ""))
                    if not telefono or tipo in ("reaction", "edit", "revoke") or (permitidos and telefono not in permitidos):
                        continue
                    almacen.eco(str(eco.get("id")), telefono, *contenido(eco))
                for m in valor.get("messages", []):
                    telefono, tipo = str(m.get("from", "")), str(m.get("type", ""))
                    if not telefono or tipo == "reaction" or (permitidos and telefono not in permitidos):
                        continue
                    texto, media_id = contenido(m)
                    id_ = almacen.entrada(str(m.get("id")), telefono, nombres.get(telefono, ""), texto, media_id)
                    if id_:
                        nuevos[telefono] = (id_, tipo)
        for telefono, (id_, tipo) in nuevos.items():
            tareas.add_task(atender_cuando_termine, telefono, id_, tipo)
        return {"ok": True}

    app.state.almacen, app.state.tienda = almacen, tienda  # para las consultas de Muse

    # ------------------------------------------------------- catalogo para Meta
    fotos_hechas: dict[str, bytes] = {}

    def articulos() -> dict[str, dict[str, Any]]:
        try:
            lista = catalogo_meta.en_venta(tienda.prendas()) if tienda else {}
        except TiendaError:
            lista = {}
        if not lista:  # una lista vacia haria que Meta borrase el catalogo
            raise HTTPException(503, "catalogo no disponible")
        return lista

    @app.get("/wa/catalogo.csv")
    def catalogo(request: Request) -> Response:
        base = f"https://{request.headers.get('host', '')}"  # detras del proxy la app solo ve http
        web = os.getenv("TIENDA_WEB_URL", "https://another-shop.vercel.app").rstrip("/")
        return Response(catalogo_meta.csv_de(articulos(), base, web), media_type="text/csv; charset=utf-8")

    @app.get("/wa/foto/{nombre}.jpg")
    def foto_catalogo(nombre: str) -> Response:
        prenda = articulos().get(nombre)
        if not prenda:
            raise HTTPException(404, "no existe")
        url = prenda["foto"]
        if url not in fotos_hechas:
            try:
                jpg = a_jpg(descargar(url), 1080)
            except Exception as error:  # noqa: BLE001
                log.warning("No se pudo preparar una foto: %s", type(error).__name__)
                raise HTTPException(502, "foto no disponible")
            if len(fotos_hechas) >= 200:
                fotos_hechas.clear()
            fotos_hechas[url] = jpg
        return Response(fotos_hechas[url], media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})

    # ------------------------------------------------------------ administracion
    @app.get("/panel")
    def panel() -> FileResponse:
        """La pagina para contestar desde el movil. No lleva datos: los pide con la clave."""
        return FileResponse(PANEL, media_type="text/html", headers=CABECERAS_PANEL)

    @app.get("/admin/conversaciones")
    def conversaciones(authorization: str = Header("")) -> dict[str, Any]:
        exigir(authorization, "BOT_ADMIN_TOKEN")
        return {"en_pausa": almacen.pausado(), "conversaciones": almacen.conversaciones()}

    @app.get("/admin/archivo")
    def archivo(id: str, authorization: str = Header("")) -> Response:
        exigir(authorization, "BOT_ADMIN_TOKEN")
        if not id.isdigit() or not almacen.tiene_archivo(id):
            raise HTTPException(404, "no existe")
        try:
            contenido, tipo = bajar(id)
        except Exception as error:  # noqa: BLE001
            log.warning("No se pudo bajar un archivo: %s", type(error).__name__)
            raise HTTPException(502, "WhatsApp no entrego el archivo (caducan a los 7 dias)")
        tipo = tipo.split(";")[0].strip().lower()
        return Response(contenido, media_type=tipo if tipo in TIPOS_SEGUROS else "application/octet-stream",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
                                 "Content-Disposition": "attachment"})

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
        almacen.esperar(datos.telefono, "la atiende una persona")  # el bot no habla encima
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
    tienda = Tienda()
    return crear_app(almacen, Cerebro(tienda, leer_ficha()), tienda=tienda)
