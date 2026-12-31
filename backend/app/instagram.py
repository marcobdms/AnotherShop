"""Publicacion del catalogo en Instagram (Instagram Graph API, content publishing).

Flujo por producto:
  1. `build_draft` arma el post (imagenes + texto) a partir del catalogo.
  2. Las imagenes se sirven como JPEG 4:5 desde `/instagram/img/...` (Instagram
     solo acepta JPEG y relaciones de aspecto entre 4:5 y 1.91:1; las fotos
     del catalogo son WEBP/JPG de ~3:4).
  3. `publish_draft` crea el contenedor, espera a que Instagram lo procese y lo
     publica. El resultado queda en `public.instagram_posts` para no repetir.

Variables de entorno:
  INSTAGRAM_ACCESS_TOKEN   token del usuario de Instagram (obligatorio)
  INSTAGRAM_USER_ID        id de la cuenta profesional (obligatorio)
  INSTAGRAM_GRAPH_HOST     por defecto https://graph.instagram.com
  INSTAGRAM_GRAPH_VERSION  por defecto v23.0
  PUBLIC_API_URL           URL publica de este backend (para servir las imagenes)
  SITE_URL                 URL de la tienda para el texto del post
  INSTAGRAM_HASHTAGS       hashtags fijos al final del texto (opcional)
"""

from __future__ import annotations

import io
import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from PIL import Image
from pydantic import BaseModel, Field
from sqlalchemy import text

from app import catalog_repository as repository
from app.admin_auth import verify_admin
from app.database import get_engine

DEFAULT_SITE_URL = "https://another-shop.vercel.app"
MAX_IMAGES = 10  # limite de Instagram por carrusel
MAX_BATCH = 5
REFRESH_WHEN_DAYS_LEFT = 15
POLL_SECONDS = 2
POLL_TRIES = 30


class InstagramError(RuntimeError):
    pass


# ---------------------------------------------------------------- configuracion


def _host(token: str = "") -> str:
    """Los tokens de Instagram Login (IG...) van a graph.instagram.com y los de
    Facebook Login (EAA...) a graph.facebook.com. INSTAGRAM_GRAPH_HOST manda."""
    configured = os.getenv("INSTAGRAM_GRAPH_HOST", "").strip().rstrip("/")
    if configured:
        return configured
    return "https://graph.facebook.com" if token.startswith("EAA") else "https://graph.instagram.com"


def _version() -> str:
    return os.getenv("INSTAGRAM_GRAPH_VERSION", "v23.0").strip()


def _user_id() -> str:
    value = os.getenv("INSTAGRAM_USER_ID", "").strip()
    if not value:
        raise InstagramError("Falta INSTAGRAM_USER_ID en el backend")
    return value


def _site_url() -> str:
    return os.getenv("SITE_URL", DEFAULT_SITE_URL).strip().rstrip("/")


def _public_api_url(request: Optional[Request] = None) -> str:
    configured = os.getenv("PUBLIC_API_URL", "").strip().rstrip("/")
    if configured:
        return configured
    if request is None:
        raise InstagramError("Falta PUBLIC_API_URL en el backend")
    base = str(request.base_url).rstrip("/")
    if base.startswith("http://") and "localhost" not in base and "127.0.0.1" not in base:
        base = "https://" + base[len("http://"):]
    return base


# ------------------------------------------------------------------------ token


def _stored_token() -> Optional[tuple[str, datetime]]:
    with get_engine().begin() as conn:
        row = conn.execute(text("select token, expira_en from public.instagram_token where id = 1")).first()
    return (row.token, row.expira_en) if row else None


def get_token() -> str:
    """Token renovado (si existe) o el de la variable de entorno."""
    stored = _stored_token()
    if stored:
        return stored[0]
    env = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
    if not env:
        raise InstagramError("Falta INSTAGRAM_ACCESS_TOKEN en el backend")
    return env


def refresh_token_if_needed() -> Optional[str]:
    """Renueva el token cuando quedan pocos dias. Devuelve un aviso, o None."""
    token = get_token()
    if "facebook" in _host(token):
        return None  # los tokens de Facebook Login no se renuevan con este endpoint
    stored = _stored_token()
    now = datetime.now(timezone.utc)
    if stored and stored[1] - now > timedelta(days=REFRESH_WHEN_DAYS_LEFT):
        return None
    try:
        response = httpx.get(
            f"{_host(token)}/refresh_access_token",
            params={"grant_type": "ig_refresh_token", "access_token": token},
            timeout=20,
        )
        data = response.json()
        if response.status_code != 200 or "access_token" not in data:
            return f"No se pudo renovar el token: {data.get('error', {}).get('message', response.status_code)}"
        expires = now + timedelta(seconds=int(data.get("expires_in", 60 * 24 * 3600)))
        with get_engine().begin() as conn:
                conn.execute(
                text(
                    "insert into public.instagram_token (id, token, expira_en) values (1, :t, :e) "
                    "on conflict (id) do update set token = :t, expira_en = :e, actualizado_en = now()"
                ),
                {"t": data["access_token"], "e": expires},
            )
        return None
    except Exception as exc:  # no debe romper la publicacion
        return f"No se pudo renovar el token: {exc}"


# -------------------------------------------------------------------- Graph API


def _graph(method: str, path: str, **params: Any) -> dict[str, Any]:
    token = get_token()
    params["access_token"] = token
    url = f"{_host(token)}/{_version()}/{path.lstrip('/')}"
    try:
        response = httpx.request(
            method, url, params=params if method == "GET" else None,
            data=params if method != "GET" else None, timeout=60,
        )
        data = response.json()
    except httpx.HTTPError as exc:
        raise InstagramError(f"No se pudo contactar con Instagram: {exc}") from exc
    if response.status_code >= 400 or "error" in data:
        err = data.get("error", {})
        raise InstagramError(err.get("error_user_msg") or err.get("message") or f"HTTP {response.status_code}")
    return data


def account_status() -> dict[str, Any]:
    uid = _user_id()
    # Funciona con ambos tipos de token: si el token no tiene acceso a esa cuenta, falla aqui.
    me = _graph("GET", uid, fields="username")
    limit = _graph("GET", f"{uid}/content_publishing_limit", fields="quota_usage,config")
    quota = (limit.get("data") or [{}])[0]
    return {
        "username": me.get("username"),
        "account_type": "profesional",
        "id_coincide": True,
        "publicaciones_24h": quota.get("quota_usage"),
        "limite_24h": (quota.get("config") or {}).get("quota_total"),
    }


# ----------------------------------------------------------------------- drafts


def _tallas_con_stock(product: dict[str, Any]) -> list[str]:
    stock = product.get("variante_tallas") or {}
    order = {t: i for i, t in enumerate(product.get("tallas") or [])}
    sizes = [t for t, n in stock.items() if int(n or 0) > 0]
    return sorted(sizes, key=lambda t: (order.get(t, 99), t))


def _precio(value: Any) -> str:
    number = float(value or 0)
    return f"${number:.0f}" if number == int(number) else f"${number:.2f}"


def build_caption(product: dict[str, Any], tallas: list[str]) -> str:
    lines = [str(product["nombre"]).strip().capitalize(), ""]
    lines.append(f"{_precio(product['precio'])} USD")
    if product.get("variante_color"):
        lines.append(f"Color: {str(product['variante_color']).lower()}")
    lines.append(f"Tallas: {' · '.join(tallas)}")
    lines += ["", f"Pidela en {_site_url().replace('https://', '')} (link en la bio)"]
    hashtags = os.getenv("INSTAGRAM_HASHTAGS", "").strip()
    if hashtags:
        lines += ["", hashtags]
    return "\n".join(lines)


def _already_published() -> dict[str, dict[str, Any]]:
    with get_engine().begin() as conn:
        rows = conn.execute(text("select producto_id, media_id, permalink, publicado_en from public.instagram_posts"))
        return {r.producto_id: {"media_id": r.media_id, "permalink": r.permalink} for r in rows}


def _catalog_products() -> list[dict[str, Any]]:
    """Productos con el stock por talla y los colores sumados de sus variantes.

    `load_catalog()` no trae el inventario: aqui se une, igual que hace la API
    publica, pero con una sola entrada por producto (un post por producto).
    """
    products = repository.load_catalog()["productos"]
    inventory = repository.load_inventory()
    merged = []
    for p in products:
        if p.get("publicado") is False:
            continue
        stock: dict[str, int] = {}
        colors: list[str] = []
        for variant in (inventory.get(str(p["id"])) or {}).get("variantes", []):
            if variant.get("color"):
                colors.append(str(variant["color"]))
            for size, qty in (variant.get("tallas") or {}).items():
                stock[size] = stock.get(size, 0) + int(qty or 0)
        merged.append({**p, "variante_tallas": stock, "variante_color": " / ".join(colors) or None})
    return merged


def build_drafts(api_base: str) -> dict[str, Any]:
    products = _catalog_products()
    published = _already_published()
    drafts, omitidos = [], []
    for p in products:
        pid = str(p["id"])
        images = [u for u in (p.get("imagenes") or ([p.get("imagen")] if p.get("imagen") else [])) if u]
        if not p.get("disponible"):
            motivo = "agotado"
        elif not _tallas_con_stock(p):
            motivo = "sin stock registrado"
        elif not images:
            motivo = "sin imagen"
        else:
            motivo = None
        if motivo:
            omitidos.append({"id": pid, "ref": p.get("ref"), "nombre": p.get("nombre"), "motivo": motivo})
            continue
        tallas = _tallas_con_stock(p)
        images = images[:MAX_IMAGES]
        drafts.append({
            "producto_id": pid,
            "ref": p.get("ref"),
            "nombre": p["nombre"],
            "tipo": "CAROUSEL" if len(images) > 1 else "IMAGE",
            "miniatura": images[0],
            "imagenes": [f"{api_base}/instagram/img/{pid}/{i}.jpg" for i in range(len(images))],
            "caption": build_caption(p, tallas),
            "publicado": pid in published,
            "permalink": (published.get(pid) or {}).get("permalink"),
        })
    return {"borradores": drafts, "omitidos": omitidos}


# ------------------------------------------------------------------- imagenes


def _jpeg_4x5(source: bytes) -> bytes:
    """JPEG RGB con relacion 4:5 (rellena con el color del borde si hace falta)."""
    image = Image.open(io.BytesIO(source))
    if image.mode in ("RGBA", "LA", "P"):
        flat = Image.new("RGB", image.size, (255, 255, 255))
        rgba = image.convert("RGBA")
        flat.paste(rgba, mask=rgba.split()[-1])
        image = flat
    else:
        image = image.convert("RGB")
    width, height = image.size
    ratio = width / height
    if ratio < 0.8:  # demasiado alta: ensanchar a 4:5
        new_w, new_h = round(height * 0.8), height
    elif ratio > 1.91:
        new_w, new_h = width, round(width / 1.91)
    else:
        new_w, new_h = width, height
    if (new_w, new_h) != (width, height):
        # El relleno toma el color de la franja de borde mas cercana, para que no
        # se note la costura con el fondo del estudio.
        def strip_color(box):
            return image.crop(box).resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))

        canvas = Image.new("RGB", (new_w, new_h), strip_color((0, 0, width, height)))
        off_x, off_y = (new_w - width) // 2, (new_h - height) // 2
        if new_w > width:
            band = max(1, width // 50)
            canvas.paste(Image.new("RGB", (off_x, new_h), strip_color((0, 0, band, height))), (0, 0))
            canvas.paste(
                Image.new("RGB", (new_w - off_x - width, new_h), strip_color((width - band, 0, width, height))),
                (off_x + width, 0),
            )
        elif new_h > height:
            band = max(1, height // 50)
            canvas.paste(Image.new("RGB", (new_w, off_y), strip_color((0, 0, width, band))), (0, 0))
            canvas.paste(
                Image.new("RGB", (new_w, new_h - off_y - height), strip_color((0, height - band, width, height))),
                (0, off_y + height),
            )
        canvas.paste(image, (off_x, off_y))
        image = canvas
    if image.width > 1440:
        image = image.resize((1440, round(image.height * 1440 / image.width)), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=90, optimize=True)
    return out.getvalue()


def product_image_jpeg(product_id: str, index: int) -> bytes:
    product = next((p for p in repository.load_catalog()["productos"] if str(p["id"]) == product_id), None)
    if not product:
        raise HTTPException(404, "Producto no encontrado")
    images = [u for u in (product.get("imagenes") or ([product.get("imagen")] if product.get("imagen") else [])) if u]
    if index < 0 or index >= len(images[:MAX_IMAGES]):
        raise HTTPException(404, "Imagen no encontrada")
    try:
        response = httpx.get(images[index], timeout=30, follow_redirects=True)
        response.raise_for_status()
        return _jpeg_4x5(response.content)
    except (httpx.HTTPError, OSError) as exc:
        raise HTTPException(502, f"No se pudo preparar la imagen: {exc}") from exc


# ------------------------------------------------------------------ publicacion


def _wait_ready(container_id: str) -> None:
    for _ in range(POLL_TRIES):
        status = _graph("GET", container_id, fields="status_code,status").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            detail = _graph("GET", container_id, fields="status").get("status")
            raise InstagramError(f"Instagram rechazo el contenido ({status}): {detail}")
        time.sleep(POLL_SECONDS)
    raise InstagramError("Instagram tardo demasiado en procesar el contenido")


def _log_attempt(draft: dict[str, Any], usuario: str, ok: bool, detalle: dict[str, Any]) -> None:
    """Deja constancia de cada intento (bueno o malo). Nunca debe romper la publicacion."""
    try:
        with get_engine().begin() as conn:
            conn.execute(
                text(
                    "insert into public.instagram_log (producto_id, nombre, ok, usuario, detalle) "
                    "values (:p, :n, :ok, :u, cast(:d as jsonb))"
                ),
                {"p": draft["producto_id"], "n": draft["nombre"], "ok": ok, "u": usuario, "d": json.dumps(detalle)},
            )
    except Exception:
        pass


def publish_draft(draft: dict[str, Any], usuario: str) -> dict[str, Any]:
    try:
        result = _publish(draft, usuario)
    except InstagramError as exc:
        _log_attempt(draft, usuario, False, {"error": str(exc), "tipo": draft["tipo"]})
        raise
    _log_attempt(draft, usuario, True, {"media_id": result["media_id"], "permalink": result["permalink"], "tipo": draft["tipo"]})
    return result


def _publish(draft: dict[str, Any], usuario: str) -> dict[str, Any]:
    uid = _user_id()
    if draft["tipo"] == "IMAGE":
        container = _graph("POST", f"{uid}/media", image_url=draft["imagenes"][0], caption=draft["caption"])["id"]
    else:
        children = []
        for url in draft["imagenes"]:
            child = _graph("POST", f"{uid}/media", image_url=url, is_carousel_item="true")["id"]
            _wait_ready(child)
            children.append(child)
        container = _graph(
            "POST", f"{uid}/media", media_type="CAROUSEL",
            children=",".join(children), caption=draft["caption"],
        )["id"]
    _wait_ready(container)
    media_id = _graph("POST", f"{uid}/media_publish", creation_id=container)["id"]
    permalink = _graph("GET", media_id, fields="permalink").get("permalink")
    with get_engine().begin() as conn:
        conn.execute(
            text(
                "insert into public.instagram_posts (producto_id, media_id, permalink, usuario) "
                "values (:p, :m, :l, :u) on conflict (producto_id) do update "
                "set media_id = :m, permalink = :l, usuario = :u, publicado_en = now()"
            ),
            {"p": draft["producto_id"], "m": media_id, "l": permalink, "u": usuario},
        )
    return {"producto_id": draft["producto_id"], "media_id": media_id, "permalink": permalink}


# ----------------------------------------------------------------------- router

router = APIRouter(prefix="/instagram", tags=["instagram"])
protected = [Depends(verify_admin)]


class PublishIn(BaseModel):
    producto_id: str
    # Por seguridad la prueba en seco es el valor por defecto.
    dry_run: bool = True
    usuario: str = "admin"


class BatchIn(BaseModel):
    cantidad: int = Field(default=3, ge=1, le=MAX_BATCH)
    dry_run: bool = True
    usuario: str = "admin"


def _guard(call):
    try:
        return call()
    except InstagramError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/img/{product_id}/{index}.jpg", summary="Imagen del producto en JPEG 4:5 (publica, la consume Instagram)")
def instagram_image(product_id: str, index: int):
    return Response(
        product_image_jpeg(product_id, index),
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/status", dependencies=protected, summary="Comprueba el token y el limite diario")
def instagram_status():
    return _guard(account_status)


@router.get("/drafts", dependencies=protected, summary="Posts preparados a partir del catalogo")
def instagram_drafts(request: Request):
    return _guard(lambda: build_drafts(_public_api_url(request)))


@router.get("/history", dependencies=protected, summary="Ultimos intentos de publicacion (buenos y malos)")
def instagram_history(limit: int = 100):
    limit = max(1, min(limit, 500))
    with get_engine().begin() as conn:
        rows = conn.execute(
            text(
                "select id, creado_en, producto_id, nombre, ok, usuario, detalle "
                "from public.instagram_log order by id desc limit :n"
            ),
            {"n": limit},
        ).mappings().all()
    return [
        {**dict(r), "creado_en": r["creado_en"].isoformat(), "detalle": r["detalle"] or {}}
        for r in rows
    ]


@router.post("/publish", dependencies=protected, summary="Publica (o simula) un producto")
def instagram_publish(body: PublishIn, request: Request):
    def run():
        drafts = build_drafts(_public_api_url(request))["borradores"]
        draft = next((d for d in drafts if d["producto_id"] == body.producto_id), None)
        if not draft:
            raise HTTPException(404, "El producto no es publicable (agotado, sin stock registrado o sin imagen)")
        if body.dry_run:
            return {"dry_run": True, "borrador": draft}
        if draft["publicado"]:
            raise HTTPException(409, "Este producto ya se publico en Instagram")
        aviso = refresh_token_if_needed()
        result = publish_draft(draft, body.usuario)
        return {"dry_run": False, **result, "aviso": aviso}

    return _guard(run)


def publish_batch(cantidad: int, usuario: str, api_base: str) -> dict[str, Any]:
    """Publica (de verdad) los siguientes `cantidad` productos pendientes.

    La usan tanto el endpoint /publish-batch como el cron automatico, para no
    duplicar la logica de "parar en el primer fallo".
    """
    pendientes = [d for d in build_drafts(api_base)["borradores"] if not d["publicado"]]
    elegidos = pendientes[:cantidad]
    aviso = refresh_token_if_needed()
    publicados, fallos = [], []
    for draft in elegidos:
        try:
            publicados.append(publish_draft(draft, usuario))
        except InstagramError as exc:
            fallos.append({"producto_id": draft["producto_id"], "error": str(exc)})
            break  # un fallo suele ser de cuenta o limite: no seguir insistiendo
    return {"publicados": publicados, "fallos": fallos, "aviso": aviso,
            "pendientes_restantes": len(pendientes) - len(publicados)}


@router.post("/publish-batch", dependencies=protected, summary="Publica (o simula) los siguientes N pendientes")
def instagram_publish_batch(body: BatchIn, request: Request):
    def run():
        if body.dry_run:
            pendientes = [d for d in build_drafts(_public_api_url(request))["borradores"] if not d["publicado"]]
            return {"dry_run": True, "pendientes_totales": len(pendientes), "borradores": pendientes[: body.cantidad]}
        resultado = publish_batch(body.cantidad, body.usuario, _public_api_url(request))
        return {"dry_run": False, **resultado}

    return _guard(run)


@router.get("/cron", dependencies=protected, summary="Configuracion del cron de publicacion automatica")
def instagram_cron_get():
    from app import instagram_cron
    return instagram_cron.get_config()


class CronIn(BaseModel):
    activo: bool
    cantidad: int = Field(ge=1, le=3)
    horarios: list[str]
    prueba_en: Optional[str] = None


@router.put("/cron", dependencies=protected, summary="Edita el cron de publicacion automatica")
def instagram_cron_put(body: CronIn):
    from app import instagram_cron
    try:
        return instagram_cron.update_config(
            activo=body.activo, cantidad=body.cantidad, horarios=body.horarios, prueba_en=body.prueba_en,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/cron/runs", dependencies=protected, summary="Ultimos disparos del cron (automaticos)")
def instagram_cron_runs(limit: int = 50):
    from app import instagram_cron
    return instagram_cron.recent_runs(limit)
