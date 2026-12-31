"""
ANOTHER NPC SHOP — FastAPI Backend
Modelos Pydantic con solo los campos necesarios por endpoint.
"""
import logging
import os
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import unicodedata
import re

from app.admin_auth import router as admin_auth_router
from app.instagram import router as instagram_router
from app import instagram_cron
from app.admin_router import router as admin_router
from app.catalog_repository import load_catalog, load_inventory, trending_product_ids
from app.checkout_router import router as checkout_router
from app.crm_router import router as crm_router

log = logging.getLogger("main")


def _cron_tick_safe() -> None:
    try:
        instagram_cron.tick()
    except Exception:  # el cron nunca debe tumbar el proceso
        log.exception("Error en el tick del cron de Instagram")


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(_cron_tick_safe, "interval", seconds=60, id="instagram_cron", max_instances=1)
    scheduler.start()
    log.info("Cron de Instagram iniciado (revisa cada 60s)")
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(
    title="Another NPC Shop API",
    description="Catálogo de ropa de Another NPC Shop",
    version="1.0.0",
    lifespan=lifespan,
    # La documentacion interactiva lista todas las rutas del admin: solo en local.
    # Para verla en produccion de forma puntual: ENABLE_API_DOCS=true.
    docs_url="/docs" if os.getenv("ENABLE_API_DOCS", "").strip().lower() == "true" else None,
    redoc_url=None,
    openapi_url="/openapi.json" if os.getenv("ENABLE_API_DOCS", "").strip().lower() == "true" else None,
)

# ── CORS ───────────────────────────────────────────────────────────────────────
# allow_methods abre GET para el público y todos los métodos para el admin.
# En producción podrías restringir allow_origins a tu dominio Vercel.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
)

# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(admin_auth_router)
app.include_router(instagram_router)
app.include_router(admin_router)
app.include_router(crm_router)
app.include_router(checkout_router)

def _normalize_sku(text: str) -> str:
    """Normaliza texto para SKU: quita acentos, mayúsculas, reemplaza espacios."""
    nfkd = unicodedata.normalize('NFKD', text)
    ascii_text = nfkd.encode('ASCII', 'ignore').decode('ASCII')
    return re.sub(r'[^A-Z0-9]', '', ascii_text.upper())


def _generate_skus(product_id: str, variantes: list) -> list[str]:
    """Genera SKUs para combinaciones con stock > 0."""
    skus = []
    for v in variantes:
        color_norm = _normalize_sku(v.get("color", ""))
        for talla, stock in v.get("tallas", {}).items():
            if stock > 0:
                skus.append(f"{product_id}-{color_norm}-{talla}")
    return skus


def _mark_trending(productos: list) -> list:
    """Marca con `trending` las prendas que se estan vendiendo (ver catalog_repository).

    Nunca se marca una prenda agotada: el fueguito solo tiene sentido sobre
    algo que todavia se puede comprar.
    """
    ids = trending_product_ids()
    for p in productos:
        p["trending"] = p.get("disponible", False) and p["id"] in ids
    return productos


def _visibles(productos: list) -> list:
    """Las prendas apagadas en Importar ("Activo") no salen en la tienda."""
    return [p for p in productos if p.get("publicado") is not False]


def _expand_products(productos: list, inventory: dict) -> list:
    """Expande productos con variantes de color en entradas separadas."""
    result = []
    for p in productos:
        pid = p["id"]
        inv = inventory.get(pid, {})
        variantes = inv.get("variantes", [])
        if variantes:
            for v in variantes:
                total_color_stock = sum(v.get("tallas", {}).values())
                expanded = {**p}
                expanded["variante_color"] = v["color"]
                expanded["variante_hex"] = v.get("hex", "#000000")
                expanded["variante_tallas"] = v.get("tallas", {})
                # Disponible solo según el toggle (ignorando el stock real por solicitud del usuario)
                expanded["disponible"] = p.get("disponible", False)
                result.append(expanded)
        else:
            result.append(p)
    return result


# ── Modelos de respuesta ───────────────────────────────────────────────────────
# Solo los campos que el frontend realmente necesita.
# FastAPI filtra automáticamente cualquier campo extra del JSON.

class VarianteColorPublic(BaseModel):
    color: str
    hex: str = "#000000"
    tallas: dict[str, int] = {}


class ProductoTarjeta(BaseModel):
    """Campos mínimos para mostrar una tarjeta en el catálogo."""
    id: str
    nombre: str
    precio: float
    imagen: str
    disponible: bool
    genero: str
    tallas: list[str]
    descripcion: str
    marca: str = ""
    variante_color: Optional[str] = None
    variante_hex: Optional[str] = None
    variante_tallas: Optional[dict[str, int]] = None
    trending: bool = False


class ProductoDetalle(BaseModel):
    """Campos completos para la página de detalle del producto."""
    id: str
    nombre: str
    precio: float
    imagen: str
    imagenes: list[str] = []
    descripcion: str
    tallas: list[str]
    genero: str
    disponible: bool
    marca: str = ""
    variantes: list[VarianteColorPublic] = []
    skus: list[str] = []
    trending: bool = False


class MetaTienda(BaseModel):
    """Solo los datos de contacto que el frontend necesita.

    Los datos bancarios NO van aqui: se sirven desde /api/checkout/metodos para
    no dejarlos en el catalogo publico que cualquiera descarga.
    """
    marca: str
    moneda: str = "USD"
    whatsapp: str
    whatsapp_mensaje: str
    paypal: str
    recargo_paypal: str


class Filtros(BaseModel):
    tallas: list[str]
    generos: list[str]


# Campos internos del negocio que nunca salen por el catalogo publico.
_PRIVATE_PRODUCT_FIELDS = {"precio_coste", "meta_id"}


def _public_catalog(catalog: dict, inventory: dict) -> dict:
    """Solo lo que la tienda necesita: sin coste, sin datos de cobro y sin historial."""
    productos = _expand_products(_mark_trending(_visibles(catalog["productos"])), inventory)
    return {
        "meta": MetaTienda(**catalog["meta"]).model_dump(),
        "filtros": catalog["filtros"],
        "productos": [{k: v for k, v in p.items() if k not in _PRIVATE_PRODUCT_FIELDS} for p in productos],
    }


# ── Endpoints públicos ─────────────────────────────────────────────────────────

@app.get(
    "/api/products",
    response_model=list[ProductoTarjeta],
    summary="Lista de productos — solo campos necesarios para las tarjetas",
)
def get_products():
    productos = _mark_trending(_visibles(load_catalog()["productos"]))
    inventory = load_inventory()
    expanded = _expand_products(productos, inventory)
    expanded.sort(key=lambda p: not p.get("disponible", False))
    return [ProductoTarjeta(**p) for p in expanded]


@app.get(
    "/api/products/{product_id}",
    response_model=ProductoDetalle,
    summary="Detalle de un producto por ID",
)
def get_product(product_id: str):
    productos = _mark_trending(_visibles(load_catalog()["productos"]))
    inventory = load_inventory()
    for p in productos:
        if p["id"] == product_id:
            inv = inventory.get(product_id, {})
            variantes_raw = inv.get("variantes", [])
            variantes = [VarianteColorPublic(**v) for v in variantes_raw]
            skus = _generate_skus(product_id, variantes_raw)
            return ProductoDetalle(**p, variantes=variantes, skus=skus)
    raise HTTPException(status_code=404, detail="Producto no encontrado")


@app.get(
    "/api/meta",
    response_model=MetaTienda,
    summary="Metadatos de contacto de la tienda",
)
def get_meta():
    return MetaTienda(**load_catalog()["meta"])


@app.get(
    "/api/filters",
    response_model=Filtros,
    summary="Opciones de filtros disponibles",
)
def get_filters():
    return Filtros(**load_catalog()["filtros"])


@app.get(
    "/api/catalog",
    summary="Catálogo de la tienda (meta + filtros + productos) — público",
)
def get_catalog():
    return _public_catalog(load_catalog(), load_inventory())


@app.get("/", include_in_schema=False)
def health():
    return {"status": "ok", "service": "Another NPC Shop API"}
