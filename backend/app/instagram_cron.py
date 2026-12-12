"""Cron de publicacion automatica en Instagram.

Un job (APScheduler, ver `main.py`) llama a `tick()` cada minuto. La
configuracion vive en `public.instagram_cron` (una sola fila) y es editable
desde el CRM (botones "Editar cron" en la pestana de Instagram).

Para no publicar dos veces el mismo horario (p.ej. si el proceso se reinicia
justo cuando toca), cada disparo deja una fila en `public.instagram_cron_runs`
con clave (fecha, hora, tipo); si ya existe, no se repite.

Seguridad anti-baneo: `cantidad` esta limitado a 1-3 por disparo (ver CronIn
en instagram_router) y lo normal es 1-2 horarios al dia — ver la recomendacion
en Instagram.jsx. El propio `publish_batch` ya para en el primer fallo.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.database import get_engine

log = logging.getLogger("instagram_cron")

DEFAULT_ZONA = "America/Caracas"
TICK_TOLERANCIA_MIN = 2  # ventana (minutos) en la que un horario se considera "a tiempo"
PRUEBA_VENTANA_MIN = 10  # si el proceso estuvo caido mas de esto, no dispara una prueba vieja


def _row() -> dict[str, Any]:
    with get_engine().begin() as conn:
        row = conn.execute(text("select * from public.instagram_cron where id = 1")).mappings().first()
        if not row:
            conn.execute(text(
                "insert into public.instagram_cron (id, activo, cantidad, horarios) "
                "values (1, true, 1, '{\"20:00\"}') on conflict (id) do nothing"
            ))
            row = conn.execute(text("select * from public.instagram_cron where id = 1")).mappings().first()
    return dict(row)


def _validar_horario(valor: str) -> str:
    partes = valor.strip().split(":")
    if len(partes) != 2 or not all(p.isdigit() for p in partes):
        raise ValueError(f"Horario invalido: {valor!r} (usa HH:MM)")
    h, m = int(partes[0]), int(partes[1])
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError(f"Horario invalido: {valor!r} (usa HH:MM)")
    return f"{h:02d}:{m:02d}"


def get_config() -> dict[str, Any]:
    row = _row()
    return {
        "activo": row["activo"],
        "cantidad": row["cantidad"],
        "horarios": sorted(row["horarios"]),
        "zona_horaria": row["zona_horaria"],
        "prueba_en": row["prueba_en"].isoformat() if row["prueba_en"] else None,
        "prueba_hecha": row["prueba_hecha"],
        "actualizado_en": row["actualizado_en"].isoformat(),
    }


def update_config(
    activo: bool, cantidad: int, horarios: list[str], prueba_en: Optional[str] = None,
) -> dict[str, Any]:
    horarios_norm = sorted({_validar_horario(h) for h in horarios}) or []
    if len(horarios_norm) * cantidad > 3:
        raise ValueError(
            "Eso son mas de 3 publicaciones automaticas al dia: Instagram puede marcar la cuenta como spam. "
            "Baja la cantidad o quita algun horario."
        )
    prueba_dt = None
    if prueba_en:
        naive_o_aware = datetime.fromisoformat(prueba_en)
        if naive_o_aware.tzinfo is None:
            # El CRM manda la hora de pared en zona_horaria (p.ej. "23:00" en
            # Venezuela), nunca la hora local del navegador de quien lo edite.
            naive_o_aware = naive_o_aware.replace(tzinfo=ZoneInfo(DEFAULT_ZONA))
        prueba_dt = naive_o_aware.astimezone(timezone.utc)
    with get_engine().begin() as conn:
        conn.execute(
            text(
                "update public.instagram_cron set activo = :a, cantidad = :c, horarios = :h, "
                "prueba_en = :p, prueba_hecha = case when :p is distinct from prueba_en then false else prueba_hecha end, "
                "actualizado_en = now() where id = 1"
            ),
            {"a": activo, "c": cantidad, "h": horarios_norm, "p": prueba_dt},
        )
    return get_config()


def recent_runs(limit: int = 50) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 200))
    with get_engine().begin() as conn:
        rows = conn.execute(
            text(
                "select fecha, hora, tipo, ejecutado_en, resultado from public.instagram_cron_runs "
                "order by ejecutado_en desc limit :n"
            ),
            {"n": limit},
        ).mappings().all()
    return [
        {**dict(r), "fecha": r["fecha"].isoformat(), "ejecutado_en": r["ejecutado_en"].isoformat()}
        for r in rows
    ]


def _ya_disparado(conn, fecha, hora: str, tipo: str) -> bool:
    row = conn.execute(
        text("select 1 from public.instagram_cron_runs where fecha = :f and hora = :h and tipo = :t"),
        {"f": fecha, "h": hora, "t": tipo},
    ).first()
    return row is not None


def _marcar_disparado(conn, fecha, hora: str, tipo: str, resultado: dict[str, Any]) -> None:
    import json
    conn.execute(
        text(
            "insert into public.instagram_cron_runs (fecha, hora, tipo, resultado) values (:f, :h, :t, cast(:r as jsonb)) "
            "on conflict (fecha, hora, tipo) do nothing"
        ),
        {"f": fecha, "h": hora, "t": tipo, "r": json.dumps(resultado)},
    )


def _api_base() -> Optional[str]:
    base = os.getenv("PUBLIC_API_URL", "").strip().rstrip("/")
    return base or None


def _ejecutar(cantidad: int, usuario: str) -> dict[str, Any]:
    from app.instagram import publish_batch

    api_base = _api_base()
    if not api_base:
        return {"error": "Falta PUBLIC_API_URL en el backend: el cron no puede armar las imagenes"}
    try:
        return publish_batch(cantidad, usuario, api_base)
    except Exception as exc:  # el cron nunca debe tumbar el proceso
        log.exception("Fallo el disparo automatico de Instagram")
        return {"error": str(exc)}


def tick() -> None:
    """Se llama cada ~60s desde el scheduler. Revisa si toca disparar algo."""
    config = _row()
    if not config["activo"]:
        return
    zona = ZoneInfo(config["zona_horaria"] or DEFAULT_ZONA)
    ahora = datetime.now(zona)
    hoy = ahora.date()

    with get_engine().begin() as conn:
        # Disparo de prueba (unico, manual, para comprobar que el cron funciona)
        prueba_en = config["prueba_en"]
        if prueba_en and not config["prueba_hecha"]:
            prueba_local = prueba_en.astimezone(zona)
            retraso = (ahora - prueba_local).total_seconds() / 60
            if 0 <= retraso <= PRUEBA_VENTANA_MIN:
                resultado = _ejecutar(config["cantidad"], "cron-prueba")
                conn.execute(text("update public.instagram_cron set prueba_hecha = true where id = 1"))
                _marcar_disparado(conn, hoy, prueba_local.strftime("%H:%M"), "prueba", resultado)
                log.info("Cron Instagram: prueba disparada -> %s", resultado)

        # Horarios recurrentes
        for horario in config["horarios"]:
            h, m = (int(x) for x in horario.split(":"))
            objetivo_min = h * 60 + m
            actual_min = ahora.hour * 60 + ahora.minute
            if abs(actual_min - objetivo_min) > TICK_TOLERANCIA_MIN:
                continue
            if _ya_disparado(conn, hoy, horario, "horario"):
                continue
            resultado = _ejecutar(config["cantidad"], "cron")
            _marcar_disparado(conn, hoy, horario, "horario", resultado)
            log.info("Cron Instagram: horario %s disparado -> %s", horario, resultado)
