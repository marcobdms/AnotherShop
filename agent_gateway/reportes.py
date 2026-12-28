"""Informes de SOLO LECTURA para consultar el estado de ventas (p. ej. desde Muse).

Son las unicas rutas que acepta AGENT_GATEWAY_READ_TOKEN. No devuelven telefonos,
emails, notas internas ni referencias de pago. Las cifras salen del mismo codigo
que usa el CRM (crm_repository), sobre el drop activo y en hora de Madrid.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from sqlalchemy import text

from app import crm_repository as repo
from app.database import get_engine
from app.drops import drop_activo

ZONA = "Europe/Madrid"
INICIO_HISTORICO = datetime(2026, 1, 1, tzinfo=ZoneInfo(ZONA))
Periodo = Literal["drop", "hoy", "ayer", "7d", "30d", "mes", "mes_anterior"]


def rango(periodo: str, ahora: datetime) -> tuple[datetime, datetime]:
    """Limites [desde, hasta) de un periodo, con dias naturales en la zona de `ahora`."""
    hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    manana = hoy + timedelta(days=1)
    if periodo == "hoy":
        return hoy, manana
    if periodo == "ayer":
        return hoy - timedelta(days=1), hoy
    if periodo in ("7d", "30d"):
        return manana - timedelta(days=int(periodo[:-1])), manana
    if periodo == "mes":
        return hoy.replace(day=1), manana
    if periodo == "mes_anterior":
        fin = hoy.replace(day=1)
        return (fin - timedelta(days=1)).replace(day=1), fin
    return INICIO_HISTORICO, manana  # drop completo


def _solo_lectura():
    """Conexion en la que Postgres rechaza cualquier escritura."""
    return get_engine().connect().execution_options(postgresql_readonly=True)


def _plain(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.astimezone(ZoneInfo(ZONA)).isoformat(timespec="minutes")
    return float(value) if type(value).__name__ == "Decimal" else value


def _rows(conn: Any, sql: str, **params: Any) -> list[dict[str, Any]]:
    return [{k: _plain(v) for k, v in row.items()} for row in conn.execute(text(sql), params).mappings().all()]


def _saldos(conn: Any) -> list[dict[str, Any]]:
    balances = repo._client_balance_rows(conn)
    nombres = {r["id"]: r["nombre"] for r in _rows(conn, "select id::text, nombre from crm.clientes")}
    out = [{"cliente": nombres.get(cid, "?"), **{k: round(v, 2) for k, v in b.items()}} for cid, b in balances.items()]
    return sorted(out, key=lambda r: -r["deuda"])


def _totales_deuda(saldos: list[dict[str, Any]]) -> dict[str, Any]:
    deben = [s for s in saldos if s["deuda"] > 0]
    return {
        "deuda_total_usd": round(sum(s["deuda"] for s in deben), 2),
        "clientes_con_deuda": len(deben),
        "saldo_a_favor_usd": round(-sum(s["deuda"] for s in saldos if s["deuda"] < 0), 2),
    }


def _bloque(kpis: dict[str, Any]) -> dict[str, Any]:
    return {
        "ventas_usd": round(kpis["net_sales"], 2),
        "pedidos": kpis["orders"],
        "unidades": kpis["units"],
        "ticket_medio_usd": round(kpis["average_ticket"], 2),
        "clientes": kpis["customers"],
        "pedidos_anulados": kpis["cancelled_orders"],
    }


def _prendas(conn: Any, venta_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for venta_id in venta_ids:
        out[venta_id] = _rows(
            conn,
            "select producto_nombre as prenda, color, talla, cantidad, precio_unitario "
            "from crm.venta_items where venta_id = cast(:v as uuid)",
            v=venta_id,
        )
    return out


def crear_router(buscar_clientes: Any) -> APIRouter:
    """`buscar_clientes(conn, texto)` es la busqueda tolerante de la pasarela."""
    router = APIRouter(prefix="/v1/reportes")

    @router.get("/resumen")
    def resumen(periodo: Periodo = "drop") -> dict[str, Any]:
        desde, hasta = rango(periodo, datetime.now(ZoneInfo(ZONA)))
        data = repo.dashboard_summary(desde, hasta, ZONA)
        with _solo_lectura() as conn:
            saldos = _saldos(conn)
        out: dict[str, Any] = {
            "moneda": "USD",
            "drop": drop_activo(),
            "periodo": periodo,
            "desde": desde.date().isoformat() if periodo != "drop" else "inicio del drop",
            "hasta": (hasta - timedelta(days=1)).date().isoformat(),
            **_bloque(data["kpis"]),
            "cobrado_usd": round(data["collections"]["total"], 2),
            "cobrado_por_metodo": data["collections"]["by_method"],
            "deuda_actual": _totales_deuda(saldos),
            "prendas_mas_vendidas": data["top_products"],
            "tallas": data["sizes"],
            "ventas_por_dia": data["sales_series"][-31:],
        }
        if periodo != "drop":
            out["periodo_anterior"] = _bloque(data["previous_kpis"])
        return out

    @router.get("/deudores")
    def deudores(limite: int = Query(default=30, ge=1, le=100)) -> dict[str, Any]:
        with _solo_lectura() as conn:
            saldos = _saldos(conn)
        deben = [s for s in saldos if s["deuda"] > 0]
        return {"moneda": "USD", "drop": drop_activo(), **_totales_deuda(saldos), "deudores": deben[:limite]}

    @router.get("/cliente")
    def cliente(nombre: str = Query(min_length=2, max_length=80)) -> dict[str, Any]:
        with _solo_lectura() as conn:
            matches = buscar_clientes(conn, nombre)
            exactos = [m for m in matches if m["exacto"]]
            elegido: Optional[dict[str, Any]] = (
                exactos[0] if len(exactos) == 1 else matches[0] if len(matches) == 1 else None
            )
            if elegido is None:
                candidatos = [{k: m[k] for k in ("nombre", "total_comprado", "total_abonado", "deuda")} for m in matches]
                return {"encontrado": False, "drop": drop_activo(), "candidatos": candidatos}
            params = {"c": elegido["id"], "d": drop_activo()}
            compras = _rows(
                conn,
                "select id::text, creada_en as fecha, total from crm.ventas where cliente_id = cast(:c as uuid) "
                "and estado = 'activa' and drop_nombre = :d order by creada_en desc limit 20",
                **params,
            )
            prendas = _prendas(conn, [c["id"] for c in compras])
            abonos = _rows(
                conn,
                "select creado_en as fecha, monto, moneda, metodo, monto_usd from crm.abonos "
                "where cliente_id = cast(:c as uuid) and drop_nombre = :d order by creado_en desc limit 20",
                **params,
            )
            devoluciones = _rows(
                conn,
                "select creada_en as fecha, producto_nombre as prenda, talla, monto from crm.devoluciones "
                "where cliente_id = cast(:c as uuid) and drop_nombre = :d order by creada_en desc limit 10",
                **params,
            )
        return {
            "encontrado": True,
            "moneda": "USD",
            "drop": params["d"],
            **{k: elegido[k] for k in ("nombre", "total_comprado", "total_abonado", "deuda")},
            "compras": [{"fecha": c["fecha"], "total": c["total"], "prendas": prendas[c["id"]]} for c in compras],
            "abonos": abonos,
            "devoluciones": devoluciones,
        }

    @router.get("/movimientos")
    def movimientos(dias: int = Query(default=7, ge=1, le=90)) -> dict[str, Any]:
        hoy, manana = rango("hoy", datetime.now(ZoneInfo(ZONA)))
        params = {"desde": hoy - timedelta(days=dias - 1), "hasta": manana, "d": drop_activo()}
        with _solo_lectura() as conn:
            ventas = _rows(
                conn,
                "select v.id::text, v.creada_en as fecha, c.nombre as cliente, v.total, v.estado "
                "from crm.ventas v join crm.clientes c on c.id = v.cliente_id "
                "where v.creada_en >= :desde and v.creada_en < :hasta and v.drop_nombre = :d "
                "order by v.creada_en desc limit 50",
                **params,
            )
            prendas = _prendas(conn, [v["id"] for v in ventas])
            abonos = _rows(
                conn,
                "select a.creado_en as fecha, c.nombre as cliente, a.monto, a.moneda, a.metodo, a.monto_usd "
                "from crm.abonos a join crm.clientes c on c.id = a.cliente_id "
                "where a.creado_en >= :desde and a.creado_en < :hasta and a.drop_nombre = :d "
                "order by a.creado_en desc limit 50",
                **params,
            )
        return {
            "moneda": "USD",
            "drop": params["d"],
            "dias": dias,
            "ventas": [{**{k: v[k] for k in ("fecha", "cliente", "total", "estado")}, "prendas": prendas[v["id"]]} for v in ventas],
            "abonos": abonos,
        }

    return router
