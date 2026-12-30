"""Pasarela HTTPS estrecha para el agente (rutina en la nube) que registra en el CRM.

El entorno de la nube no permite conexiones directas a Postgres, y darle SQL libre
a un agente que lee texto escrito por otro agente seria demasiado poder. Esta
pasarela expone SOLO lo que hace falta, con las comprobaciones duras aqui (no en
el prompt):

  lectura : prenda, cliente (busqueda tolerante), resumen de cliente, referencia de pago, registro de propuesta
  escritura: crear cliente, registrar venta, registrar abono (todo con la etiqueta puente:<id>)
  correcciones: stock de una talla, cambio de talla en una venta, prenda visible o agotada, devolucion (solo drop activo)
  informes : /v1/reportes/* (reportes.py); la clave de SOLO LECTURA del puente llega unicamente ahi

Se conecta con el rol restringido ai_ops (sin DELETE, sin tablas de administracion;
todo queda en public.audit_log). Auth: Bearer (AGENT_GATEWAY_TOKEN). Para informes vale ademas la clave que genera
el puente, comprobada contra la huella que este publica (no hay que configurarla).
"""
from __future__ import annotations

import difflib
import hashlib
import hmac
import json
import os
import re
import threading
import time
import unicodedata
import urllib.request
from collections import deque
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Callable, Literal, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app import crm_repository as repo
from app.database import get_engine
from app.drops import drop_activo
from reportes import crear_router

USUARIO = "claude"
RATE_PER_MINUTE = 120
MAX_BODY_BYTES = 32 * 1024
PRICE_MIN_RATIO = Decimal("0.5")   # el precio vendido debe estar entre 50 % y 150 % del catalogo
PRICE_MAX_RATIO = Decimal("1.5")
MAX_QTY_PER_ITEM = 5
MAX_SALE_USD = Decimal("1000")
MAX_PAYMENT_USD = Decimal("1500")
MAX_STOCK = 20          # existencias maximas que puede dejar una correccion
MAX_STOCK_DELTA = 5     # cuanto puede subir o bajar de una vez
PROPOSAL_ID = re.compile(r"^[a-f0-9]{32}$")
BRIDGE_URL_DEFAULT = "https://2tasssotwslk9n20cxbtrcu1.178.104.122.41.sslip.io"


# ------------------------------------------------------- clave de solo lectura
def _descargar_huella(url: str) -> str:
    with urllib.request.urlopen(url, timeout=10) as resp:  # noqa: S310 (https comprobado abajo)
        return str(json.loads(resp.read(1000))["sha256"])


class LectorPuente:
    """Valida la clave de lectura del puente contra la huella que este publica por HTTPS."""

    TTL = 300      # una clave cambiada deja de valer en 5 minutos como mucho
    REINTENTO = 30  # nadie puede hacernos llamar al puente mas a menudo que esto

    def __init__(self, bridge_url: str, descargar: Callable[[str], str] = _descargar_huella) -> None:
        if not bridge_url.startswith("https://"):
            raise RuntimeError("BRIDGE_PUBLIC_URL debe ser https")
        self.url = bridge_url.rstrip("/") + "/huella-lectura"
        self.descargar = descargar
        self._lock = threading.Lock()
        self._huella = ""
        self._vista = self._intento = float("-inf")

    def valida(self, candidata: bytes) -> bool:
        digest = hashlib.sha256(candidata).hexdigest()
        with self._lock:
            now = time.monotonic()
            vigente = now - self._vista < self.TTL
            if not (vigente and hmac.compare_digest(digest, self._huella)) and now - self._intento >= self.REINTENTO:
                self._intento = now
                try:
                    self._huella, self._vista = self.descargar(self.url), now
                except Exception:  # noqa: BLE001 - sin puente no hay huella nueva
                    pass
            return now - self._vista < self.TTL and hmac.compare_digest(digest, self._huella)


# ---------------------------------------------------------------- utilidades
def _norm(value: str) -> str:
    base = unicodedata.normalize("NFKD", value or "")
    base = "".join(ch for ch in base if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", base.lower()).strip()


def _q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _num(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    return value


def _rows(result: Any) -> list[dict[str, Any]]:
    return [{k: _num(v) if not hasattr(v, "isoformat") else v.isoformat() for k, v in row.items()} for row in result.mappings().all()]


def _like(term: str) -> str:
    return "%" + term.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"


def _fail(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status_code=status, detail={"codigo": code, "mensaje": message, **extra})


def _tag(proposal_id: str) -> str:
    if not PROPOSAL_ID.match(proposal_id or ""):
        raise _fail(422, "proposal_id_invalido", "proposal_id debe ser el id de 32 hex de la propuesta del puente")
    return f"puente:{proposal_id}"


# ------------------------------------------------------------------- modelos
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ClienteNuevo(_Strict):
    proposal_id: str
    nombre: str = Field(min_length=2, max_length=80)
    forzar: bool = False  # crear aunque haya nombres parecidos (solo si Marco/propuesta lo aclara)


class ItemVenta(_Strict):
    producto_id: str = Field(min_length=1, max_length=20)
    variante_id: str = Field(min_length=36, max_length=36)
    talla: str = Field(min_length=1, max_length=12)
    cantidad: int = Field(default=1, ge=1, le=MAX_QTY_PER_ITEM)
    precio_unitario: float = Field(gt=0, le=100000)


class VentaNueva(_Strict):
    proposal_id: str
    cliente_id: str = Field(min_length=36, max_length=36)
    items: list[ItemVenta] = Field(min_length=1, max_length=20)
    nota: str = Field(default="", max_length=200)
    permitir_repetida: bool = False  # la clienta ya tiene esa prenda en el drop: solo si se aclaro


class AbonoNuevo(_Strict):
    proposal_id: str
    cliente_id: str = Field(min_length=36, max_length=36)
    monto: float = Field(gt=0, le=100_000_000)
    moneda: Literal["usd", "bs", "eur", "usdt"]
    metodo: Literal["desconocido", "efectivo", "transferencia", "zelle", "binance", "paypal", "pago_movil"] = "desconocido"
    tasa: Optional[float] = Field(default=None, gt=0, le=1_000_000)
    referencia: str = Field(default="", max_length=60)
    detalle: str = Field(default="", max_length=150)


class StockCorreccion(_Strict):
    proposal_id: str
    producto_id: str = Field(min_length=1, max_length=20)
    variante_id: str = Field(min_length=36, max_length=36)
    talla: str = Field(min_length=1, max_length=12)
    stock_actual: int = Field(ge=0, le=1000)  # lo que se leyo justo antes: si cambio, no se escribe
    stock_nuevo: int = Field(ge=0, le=MAX_STOCK)


class CambioTalla(_Strict):
    proposal_id: str
    venta_id: str = Field(min_length=36, max_length=36)
    producto_id: str = Field(min_length=1, max_length=20)
    talla_actual: str = Field(min_length=1, max_length=12)
    talla_nueva: str = Field(min_length=1, max_length=12)
    variante_id_nueva: str = Field(min_length=36, max_length=36)


class Disponibilidad(_Strict):
    proposal_id: str
    producto_id: str = Field(min_length=1, max_length=20)
    disponible: bool


class Devolucion(_Strict):
    proposal_id: str
    venta_id: str = Field(min_length=36, max_length=36)
    producto_id: str = Field(min_length=1, max_length=20)
    talla: str = Field(min_length=1, max_length=12)
    stock_ya_corregido: bool  # true: la unidad ya se sumo al stock aparte; no se suma otra vez
    motivo: str = Field(min_length=3, max_length=150)


# --------------------------------------------------------------- consultas
def _find_registro(conn: Any, tag: str) -> dict[str, list[dict[str, Any]]]:
    pat = tag + "%"
    ventas = _rows(conn.execute(text("select id::text, cliente_id::text, estado, total, creada_en, nota from crm.ventas where nota like :p"), {"p": pat}))
    abonos = _rows(conn.execute(text("select id::text, cliente_id::text, monto, moneda, metodo, monto_usd, creado_en, nota from crm.abonos where nota like :p"), {"p": pat}))
    clientes = _rows(conn.execute(text("select id::text, nombre from crm.clientes where notas like :p"), {"p": pat}))
    return {"ventas": ventas, "abonos": abonos, "clientes": clientes}


def _balance(conn: Any, cliente_id: str) -> dict[str, Any]:
    rows = _rows(conn.execute(
        text("select total_comprado, total_abonado, deuda from crm.clientes_balance_drop where cliente_id = cast(:c as uuid) and drop_nombre = :d"),
        {"c": cliente_id, "d": drop_activo()},
    ))
    return rows[0] if rows else {"total_comprado": 0.0, "total_abonado": 0.0, "deuda": 0.0}


def _require_client(conn: Any, cliente_id: str) -> dict[str, Any]:
    rows = _rows(conn.execute(text("select id::text, nombre from crm.clientes where id = cast(:c as uuid)"), {"c": cliente_id}))
    if not rows:
        raise _fail(404, "cliente_no_existe", "no existe ese cliente_id")
    return rows[0]


def _prenda_activa(conn: Any, producto_id: str) -> dict[str, Any]:
    """La prenda, solo si es del drop activo: los drops cerrados no se corrigen."""
    rows = _rows(conn.execute(
        text("select id, nombre, disponible, drop_nombre from public.productos where id = :p"), {"p": producto_id}
    ))
    if not rows:
        raise _fail(404, "prenda_no_existe", f"la prenda {producto_id} no existe en el catalogo")
    if rows[0]["drop_nombre"] != drop_activo():
        raise _fail(422, "drop_cerrado", f"la prenda {producto_id} no es del drop activo: avisa a Marco")
    return rows[0]


def _stock(conn: Any, producto_id: str, variante_id: str, talla: str) -> int:
    """Existencias de una talla, bloqueando la fila hasta el final de la transaccion."""
    rows = _rows(conn.execute(
        text(
            "select i.stock from public.inventario i join public.variantes v on v.id = i.variante_id "
            "where i.variante_id = cast(:v as uuid) and i.talla = :t and v.producto_id = :p for update of i"
        ),
        {"v": variante_id, "t": talla, "p": producto_id},
    ))
    if not rows:
        raise _fail(422, "talla_no_existe", f"la prenda {producto_id} no tiene esa talla en ese color: avisa a Marco")
    return int(rows[0]["stock"] or 0)


def _poner_stock(conn: Any, variante_id: str, talla: str, stock: int) -> None:
    conn.execute(
        text(
            "update public.inventario set stock = :s, disponible = :d, actualizado_en = current_timestamp "
            "where variante_id = cast(:v as uuid) and talla = :t"
        ),
        {"s": stock, "d": stock > 0, "v": variante_id, "t": talla},
    )


def _variante_de_linea(conn: Any, producto_id: str, linea: dict[str, Any]) -> str:
    """La variante actual de una linea vendida: la suya o, si el catalogo se reimporto, la del mismo color."""
    filas = _rows(conn.execute(
        text(
            "select v.id::text, v.color from public.variantes v join public.inventario i on i.variante_id = v.id "
            "where v.producto_id = :p and i.talla = :t"
        ),
        {"p": producto_id, "t": linea["talla"]},
    ))
    misma = [f for f in filas if f["id"] == linea["variante_id"]]
    color = [f for f in filas if _norm(f["color"]) == _norm(linea["color"])]
    elegidas = misma or color or filas
    if len(elegidas) != 1:
        raise _fail(422, "talla_no_existe", f"no esta claro a que color y talla de {producto_id} devolver la unidad: avisa a Marco")
    return elegidas[0]["id"]


def _devolver_linea(conn: Any, item_id: str, motivo: str, etiqueta: str) -> dict[str, Any]:
    """ai_ops no puede borrar: la linea la saca una funcion de la base (021_devolucion_agentes.sql)."""
    return conn.execute(
        text("select crm.devolver_linea(cast(:i as uuid), :m, :e)"), {"i": item_id, "m": motivo, "e": etiqueta}
    ).scalar_one()


def _search_clients(conn: Any, q: str) -> list[dict[str, Any]]:
    """Busqueda tolerante a acentos y parecidos, con el saldo del drop activo."""
    wanted = _norm(q)
    matches = []
    for row in _rows(conn.execute(text("select id::text, nombre, telefono from crm.clientes"))):
        name = _norm(row["nombre"])
        ratio = difflib.SequenceMatcher(None, wanted, name).ratio()
        first = name.split(" ")[0] if name else ""
        contains = wanted in name or name in wanted
        if contains or ratio >= 0.7 or difflib.SequenceMatcher(None, wanted, first).ratio() >= 0.8:
            matches.append((1.0 if name == wanted else max(ratio, 0.75 if contains else 0), row))
    matches.sort(key=lambda m: -m[0])
    return [
        {**row, "parecido": round(score, 2), "exacto": _norm(row["nombre"]) == wanted, **_balance(conn, row["id"])}
        for score, row in matches[:10]
    ]


# ----------------------------------------------------------------- aplicacion
def create_app(token: Optional[str] = None, lector: Optional[LectorPuente] = None) -> FastAPI:
    token = token if token is not None else os.getenv("AGENT_GATEWAY_TOKEN", "")
    if len(token) < 32:
        raise RuntimeError("AGENT_GATEWAY_TOKEN debe existir y tener al menos 32 caracteres")

    app = FastAPI(title="anothershop-agent-gateway", docs_url=None, redoc_url=None, openapi_url=None)
    hits: deque[float] = deque()

    @app.middleware("http")
    async def guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.url.path == "/health":
            return await call_next(request)
        header = request.headers.get("authorization", "")
        candidate = header[7:].strip().encode() if header.lower().startswith("bearer ") else b""
        full = hmac.compare_digest(candidate, token.encode())
        # la clave del puente SOLO sirve para leer informes; en el resto es un token invalido
        solo_informes = request.method == "GET" and request.url.path.startswith("/v1/reportes/")
        if not full and not (
            solo_informes and lector and candidate and await run_in_threadpool(lector.valida, candidate)
        ):
            return JSONResponse({"detail": {"codigo": "no_autorizado", "mensaje": "token invalido"}}, status_code=401)
        now = time.time()
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= RATE_PER_MINUTE:
            return JSONResponse({"detail": {"codigo": "limite", "mensaje": "demasiadas peticiones"}}, status_code=429)
        hits.append(now)
        declared = request.headers.get("content-length", "0")
        if declared.isdigit() and int(declared) > MAX_BODY_BYTES:
            return JSONResponse({"detail": {"codigo": "cuerpo_grande", "mensaje": "cuerpo demasiado grande"}}, status_code=413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # ------------------------------------------------------------- lectura
    @app.get("/v1/prendas/{prenda_id}")
    def prenda(prenda_id: str) -> dict[str, Any]:
        with get_engine().connect() as conn:
            head = _rows(conn.execute(
                text("select id, nombre, marca, descripcion, precio, disponible, categoria, drop_nombre from public.productos where id = :i"),
                {"i": prenda_id},
            ))
            if not head:
                raise _fail(404, "prenda_no_existe", f"la prenda {prenda_id} no existe en el catalogo")
            variantes = _rows(conn.execute(
                text(
                    "select v.id::text as variante_id, v.color, i.talla, i.stock, i.disponible "
                    "from public.variantes v left join public.inventario i on i.variante_id = v.id "
                    "where v.producto_id = :i order by v.orden, i.talla"
                ),
                {"i": prenda_id},
            ))
        return {**head[0], "variantes": variantes}

    @app.get("/v1/clientes")
    def clientes(q: str) -> dict[str, Any]:
        if len(_norm(q)) < 2:
            raise _fail(422, "busqueda_corta", "escribe al menos 2 letras")
        with get_engine().connect() as conn:
            out = _search_clients(conn, q)
        return {"drop": drop_activo(), "coincidencias": out}

    @app.get("/v1/clientes/{cliente_id}")
    def cliente(cliente_id: str) -> dict[str, Any]:
        with get_engine().connect() as conn:
            base = _require_client(conn, cliente_id)
            drop = drop_activo()
            ventas = _rows(conn.execute(
                text("select id::text, total, creada_en, nota from crm.ventas where cliente_id = cast(:c as uuid) and estado = 'activa' and drop_nombre = :d order by creada_en desc limit 20"),
                {"c": cliente_id, "d": drop},
            ))
            for venta in ventas:
                venta["prendas"] = _rows(conn.execute(
                    text("select producto_id, producto_nombre, color, talla, cantidad, precio_unitario from crm.venta_items where venta_id = cast(:v as uuid)"),
                    {"v": venta["id"]},
                ))
            abonos = _rows(conn.execute(
                text("select id::text, monto, moneda, metodo, monto_usd, left(nota, 100) as nota, creado_en from crm.abonos where cliente_id = cast(:c as uuid) and drop_nombre = :d order by creado_en desc limit 15"),
                {"c": cliente_id, "d": drop},
            ))
            devoluciones = _rows(conn.execute(
                text("select producto_id, producto_nombre, talla, monto, motivo, creada_en from crm.devoluciones where cliente_id = cast(:c as uuid) and drop_nombre = :d order by creada_en desc limit 10"),
                {"c": cliente_id, "d": drop},
            ))
            return {**base, "drop": drop, **_balance(conn, cliente_id), "ventas_activas": ventas, "abonos_recientes": abonos, "devoluciones": devoluciones}

    @app.get("/v1/referencias")
    def referencia(ref: str) -> dict[str, Any]:
        ref = ref.strip()
        if len(ref) < 4:
            raise _fail(422, "referencia_corta", "la referencia debe tener al menos 4 caracteres")
        with get_engine().connect() as conn:
            rows = _rows(conn.execute(
                text("select a.id::text, c.nombre, a.monto, a.moneda, a.creado_en from crm.abonos a join crm.clientes c on c.id = a.cliente_id where a.nota ilike :p escape '\\' limit 5"),
                {"p": _like(ref)},
            ))
        return {"existe": bool(rows), "abonos": rows}

    @app.get("/v1/propuestas/{proposal_id}/registro")
    def registro(proposal_id: str) -> dict[str, Any]:
        tag = _tag(proposal_id)
        with get_engine().connect() as conn:
            found = _find_registro(conn, tag)
        return {"etiqueta": tag, "registrada": any(found.values()), **found}

    # ------------------------------------------------------------ escritura
    @app.post("/v1/clientes", status_code=201)
    def crear_cliente(body: ClienteNuevo) -> JSONResponse:
        tag = _tag(body.proposal_id)
        wanted = _norm(body.nombre)
        with get_engine().begin() as conn:
            conn.execute(text("select pg_advisory_xact_lock(hashtext(:t))"), {"t": tag})
            found = _find_registro(conn, tag)["clientes"]
            if found:
                return JSONResponse({"ya_registrado": True, "cliente": found[0]}, status_code=200)
            similar = []
            for row in _rows(conn.execute(text("select id::text, nombre from crm.clientes"))):
                name = _norm(row["nombre"])
                if name == wanted or wanted in name or name in wanted or difflib.SequenceMatcher(None, wanted, name).ratio() >= 0.8:
                    similar.append(row)
            if similar and not body.forzar:
                raise _fail(409, "cliente_parecido", "ya hay clientes con nombre igual o parecido: usa uno de ellos o repite con forzar=true si es otra persona", similares=similar)
            created = repo.create_client({"nombre": body.nombre, "notas": tag})
        return JSONResponse({"ya_registrado": False, "cliente": {"id": created["id"], "nombre": created["nombre"]}}, status_code=201)

    @app.post("/v1/ventas", status_code=201)
    def crear_venta(body: VentaNueva) -> JSONResponse:
        tag = _tag(body.proposal_id)
        with get_engine().begin() as conn:
            conn.execute(text("select pg_advisory_xact_lock(hashtext(:t))"), {"t": tag})
            existing = _find_registro(conn, tag)["ventas"]
            if existing:
                return JSONResponse({"ya_registrada": True, "venta": existing[0]}, status_code=200)
            cliente_row = _require_client(conn, body.cliente_id)
            total = Decimal("0")
            for item in body.items:
                catalog = _rows(conn.execute(
                    text(
                        "select p.precio, p.disponible, p.nombre from public.variantes v join public.productos p on p.id = v.producto_id "
                        "where v.id = cast(:v as uuid) and p.id = :p"
                    ),
                    {"v": item.variante_id, "p": item.producto_id},
                ))
                if not catalog:
                    raise _fail(422, "variante_no_corresponde", f"la variante no pertenece a la prenda {item.producto_id}")
                if not catalog[0]["disponible"]:
                    raise _fail(422, "prenda_agotada", f"la prenda {item.producto_id} esta marcada como agotada")
                catalog_price = Decimal(str(catalog[0]["precio"]))
                price = Decimal(str(item.precio_unitario))
                if catalog_price > 0 and not (catalog_price * PRICE_MIN_RATIO <= price <= catalog_price * PRICE_MAX_RATIO):
                    raise _fail(422, "precio_fuera_de_rango", f"precio {price} muy distinto al de catalogo {catalog_price} para {item.producto_id}: dejala pendiente y avisa a Marco")
                if not body.permitir_repetida:
                    dup = _rows(conn.execute(
                        text(
                            "select v.id::text from crm.ventas v join crm.venta_items i on i.venta_id = v.id "
                            "where v.cliente_id = cast(:c as uuid) and v.estado = 'activa' and v.drop_nombre = :d and i.producto_id = :p limit 1"
                        ),
                        {"c": body.cliente_id, "d": drop_activo(), "p": item.producto_id},
                    ))
                    if dup:
                        raise _fail(409, "prenda_repetida", f"{cliente_row['nombre']} ya tiene la prenda {item.producto_id} en una compra activa del drop")
                total += price * item.cantidad
            if total > MAX_SALE_USD:
                raise _fail(422, "total_excesivo", f"total {total} supera el limite de {MAX_SALE_USD}: dejala pendiente y avisa a Marco")
            items = [i.model_dump() for i in body.items]
            try:
                sale = repo.create_sale_tx(conn, body.cliente_id, items, USUARIO, f"{tag} {body.nota}".strip())
            except ValueError as exc:
                raise _fail(422, "venta_rechazada", str(exc)) from exc
            balance = _balance(conn, body.cliente_id)
        return JSONResponse({"ya_registrada": False, "venta_id": sale["id"], "total": sale["total"], "saldo_cliente": balance}, status_code=201)

    @app.post("/v1/abonos", status_code=201)
    def crear_abono(body: AbonoNuevo) -> JSONResponse:
        tag = _tag(body.proposal_id)
        monto = Decimal(str(body.monto))
        if body.moneda in ("usd", "usdt"):
            monto_usd = monto
        else:
            if not body.tasa:
                raise _fail(422, "falta_tasa", "bs y eur requieren tasa (bs: Bs por USD; eur: USD por EUR)")
            tasa = Decimal(str(body.tasa))
            monto_usd = monto / tasa if body.moneda == "bs" else monto * tasa
        monto_usd = _q2(monto_usd)
        if monto_usd <= 0 or monto_usd > MAX_PAYMENT_USD:
            raise _fail(422, "monto_fuera_de_rango", f"monto equivalente {monto_usd} USD fuera de rango (max {MAX_PAYMENT_USD}): dejala pendiente y avisa a Marco")
        nota = f"{tag} {body.referencia} {body.detalle}".strip()
        with get_engine().begin() as conn:
            conn.execute(text("select pg_advisory_xact_lock(hashtext(:t))"), {"t": tag})
            existing = _find_registro(conn, tag)["abonos"]
            if existing:
                return JSONResponse({"ya_registrado": True, "abono": existing[0]}, status_code=200)
            if body.referencia.strip():
                conn.execute(text("select pg_advisory_xact_lock(hashtext(:t))"), {"t": "ref:" + _norm(body.referencia)})
                clash = _rows(conn.execute(
                    text("select a.id::text, c.nombre from crm.abonos a join crm.clientes c on c.id = a.cliente_id where a.nota ilike :p escape '\\' limit 1"),
                    {"p": _like(body.referencia.strip())},
                ))
                if clash:
                    raise _fail(409, "referencia_duplicada", f"la referencia ya esta registrada ({clash[0]['nombre']}): rechaza la propuesta como duplicada")
            _require_client(conn, body.cliente_id)
            try:
                payment = repo.create_payment_tx(
                    conn,
                    body.cliente_id,
                    {
                        "monto": body.monto,
                        "moneda": body.moneda,
                        "metodo": body.metodo,
                        "tasa": body.tasa if body.moneda != "usd" else None,
                        "monto_usd": monto_usd,
                        "usuario": USUARIO,
                        "nota": nota[:300],
                    },
                )
            except ValueError as exc:
                raise _fail(422, "abono_rechazado", str(exc)) from exc
            balance = _balance(conn, body.cliente_id)
        return JSONResponse({"ya_registrado": False, "abono_id": payment["id"], "monto_usd": float(monto_usd), "saldo_cliente": balance}, status_code=201)

    # --------------------------------------------------------- correcciones
    @app.post("/v1/correcciones/stock")
    def corregir_stock(body: StockCorreccion) -> dict[str, Any]:
        tag = _tag(body.proposal_id)
        with get_engine().begin() as conn:
            _prenda_activa(conn, body.producto_id)
            actual = _stock(conn, body.producto_id, body.variante_id, body.talla)
            if actual == body.stock_nuevo:
                return {"ya_aplicado": True, "etiqueta": tag, "stock": actual}
            if actual != body.stock_actual:
                raise _fail(409, "stock_cambiado", f"el stock ahora es {actual}, no {body.stock_actual}: vuelve a leer la prenda")
            if abs(body.stock_nuevo - actual) > MAX_STOCK_DELTA:
                raise _fail(422, "cambio_excesivo", f"de {actual} a {body.stock_nuevo} es demasiado de una vez: dejala pendiente y avisa a Marco")
            _poner_stock(conn, body.variante_id, body.talla, body.stock_nuevo)
        return {"ya_aplicado": False, "etiqueta": tag, "stock_antes": actual, "stock": body.stock_nuevo}

    @app.post("/v1/correcciones/talla")
    def cambiar_talla(body: CambioTalla) -> dict[str, Any]:
        """Cambia la talla de una linea ya vendida. No toca precio, total ni abonos."""
        tag = _tag(body.proposal_id)
        with get_engine().begin() as conn:
            conn.execute(text("select pg_advisory_xact_lock(hashtext(:t))"), {"t": tag})
            venta = _rows(conn.execute(
                text("select estado, drop_nombre, nota from crm.ventas where id = cast(:v as uuid) for update"),
                {"v": body.venta_id},
            ))
            if not venta:
                raise _fail(404, "venta_no_existe", "no existe esa venta_id")
            nota = venta[0]["nota"] or ""
            if tag in nota:
                return {"ya_aplicado": True, "etiqueta": tag}
            if venta[0]["estado"] != "activa" or venta[0]["drop_nombre"] != drop_activo():
                raise _fail(422, "venta_no_editable", "solo se cambian ventas activas del drop activo")
            _prenda_activa(conn, body.producto_id)
            lineas = _rows(conn.execute(
                text(
                    "select id::text, variante_id::text, talla, cantidad from crm.venta_items "
                    "where venta_id = cast(:v as uuid) and producto_id = :p and talla = :t"
                ),
                {"v": body.venta_id, "p": body.producto_id, "t": body.talla_actual},
            ))
            if len(lineas) != 1:
                raise _fail(422, "linea_no_clara", f"la venta tiene {len(lineas)} lineas de esa prenda y talla: avisa a Marco")
            linea = lineas[0]
            if (linea["variante_id"], linea["talla"]) == (body.variante_id_nueva, body.talla_nueva):
                raise _fail(422, "sin_cambios", "la venta ya tiene esa talla y color")
            cantidad = int(linea["cantidad"])
            libres = _stock(conn, body.producto_id, body.variante_id_nueva, body.talla_nueva)
            if libres < cantidad:
                raise _fail(422, "sin_stock", f"no queda stock de la talla {body.talla_nueva}")
            color = _rows(conn.execute(
                text("select color, color_hex from public.variantes where id = cast(:v as uuid)"),
                {"v": body.variante_id_nueva},
            ))[0]
            try:  # la variante vieja puede no existir ya (catalogo reimportado)
                antes = _stock(conn, body.producto_id, linea["variante_id"], linea["talla"])
                _poner_stock(conn, linea["variante_id"], linea["talla"], antes + cantidad)
                repuesto = True
            except HTTPException:
                repuesto = False
            _poner_stock(conn, body.variante_id_nueva, body.talla_nueva, libres - cantidad)
            conn.execute(
                text(
                    "update crm.venta_items set variante_id = cast(:n as uuid), talla = :t, color = :c, "
                    "color_hex = :h where id = cast(:i as uuid)"
                ),
                {"n": body.variante_id_nueva, "t": body.talla_nueva, "c": color["color"],
                 "h": color["color_hex"] or "#000000", "i": linea["id"]},
            )
            anotacion = f"{tag} talla {body.producto_id}: {body.talla_actual} -> {body.talla_nueva}."
            conn.execute(
                text("update crm.ventas set nota = :n where id = cast(:v as uuid)"),
                {"n": f"{nota} {anotacion}".strip(), "v": body.venta_id},
            )
        return {"ya_aplicado": False, "etiqueta": tag, "cantidad": cantidad, "stock_anterior_repuesto": repuesto}

    @app.post("/v1/correcciones/disponibilidad")
    def disponibilidad(body: Disponibilidad) -> dict[str, Any]:
        tag = _tag(body.proposal_id)
        with get_engine().begin() as conn:
            prenda_row = _prenda_activa(conn, body.producto_id)
            if bool(prenda_row["disponible"]) == body.disponible:
                return {"ya_aplicado": True, "etiqueta": tag, "disponible": body.disponible}
            conn.execute(
                text("update public.productos set disponible = :d where id = :p"),
                {"d": body.disponible, "p": body.producto_id},
            )
        return {"ya_aplicado": False, "etiqueta": tag, "disponible": body.disponible}

    @app.post("/v1/correcciones/devolucion")
    def devolucion(body: Devolucion) -> dict[str, Any]:
        """Saca una prenda devuelta de su compra y baja la deuda. Si era la unica, la compra queda anulada."""
        tag = _tag(body.proposal_id)
        with get_engine().begin() as conn:
            conn.execute(text("select pg_advisory_xact_lock(hashtext(:t))"), {"t": tag})
            if _rows(conn.execute(text("select id::text from crm.ventas where nota like :p"), {"p": f"%{tag} devolucion%"})):
                return {"ya_aplicado": True, "etiqueta": tag}
            venta = _rows(conn.execute(
                text("select cliente_id::text, estado, drop_nombre, total from crm.ventas where id = cast(:v as uuid) for update"),
                {"v": body.venta_id},
            ))
            if not venta:
                raise _fail(404, "venta_no_existe", "no existe esa venta_id")
            if venta[0]["estado"] != "activa" or venta[0]["drop_nombre"] != drop_activo():
                raise _fail(422, "venta_no_editable", "solo se devuelven prendas de ventas activas del drop activo")
            _prenda_activa(conn, body.producto_id)
            lineas = _rows(conn.execute(
                text(
                    "select id::text, variante_id::text, talla, color, cantidad, subtotal from crm.venta_items "
                    "where venta_id = cast(:v as uuid) and producto_id = :p and talla = :t"
                ),
                {"v": body.venta_id, "p": body.producto_id, "t": body.talla},
            ))
            if len(lineas) != 1 or int(lineas[0]["cantidad"]) != 1:
                raise _fail(422, "linea_no_clara", "la venta no tiene exactamente una unidad de esa prenda y talla: avisa a Marco")
            linea = lineas[0]
            asignado = conn.execute(
                text("select coalesce(sum(monto), 0) from crm.abono_asignaciones where venta_id = cast(:v as uuid)"),
                {"v": body.venta_id},
            ).scalar_one()
            if float(asignado) > float(venta[0]["total"]) - float(linea["subtotal"]):
                raise _fail(422, "venta_abonada", "esa compra ya tiene abonos que habria que repartir: que Marco la devuelva desde el panel")
            stock = None
            if not body.stock_ya_corregido:
                variante = _variante_de_linea(conn, body.producto_id, linea)
                stock = _stock(conn, body.producto_id, variante, body.talla) + 1
                _poner_stock(conn, variante, body.talla, stock)
                conn.execute(text("update public.productos set disponible = true where id = :p"), {"p": body.producto_id})
            hecho = _devolver_linea(conn, linea["id"], body.motivo, tag)
            balance = _balance(conn, venta[0]["cliente_id"])
        return {"ya_aplicado": False, "etiqueta": tag, **hecho, "stock": stock, "saldo_cliente": balance}

    app.include_router(crear_router(_search_clients))
    return app


# uvicorn gateway:app. Si falta el token el proceso no arranca (nunca queda abierto).
# Los tests ponen GATEWAY_TESTING=1 y usan create_app() con su propio token.
app: Optional[FastAPI] = (
    None
    if os.getenv("GATEWAY_TESTING") == "1"
    else create_app(lector=LectorPuente(os.getenv("BRIDGE_PUBLIC_URL", BRIDGE_URL_DEFAULT)))
)
