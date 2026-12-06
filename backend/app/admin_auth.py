"""Login de administradores y sesion firmada para /admin y /crm.

Antes: el navegador llevaba un token compartido (VITE_ADMIN_TOKEN) dentro del
JavaScript publico y las contrasenas vivian en texto plano en public.admin_users,
legibles con la anon key de Supabase. Ahora la contrasena se comprueba en el
servidor (bcrypt) y el navegador recibe un token de sesion firmado y con
caducidad. Nada secreto viaja en el bundle.

Variables de entorno:
  ADMIN_JWT_SECRET          Clave para firmar sesiones (obligatoria, 32+ caracteres:
                            `openssl rand -hex 32`).
  ADMIN_SESSION_HOURS       Duracion de la sesion (por defecto 12).
  ALLOW_LEGACY_ADMIN_TOKEN  "true" (por defecto) mientras haya frontends antiguos
                            desplegados; "false" al terminar la migracion. Con "false"
                            ADMIN_TOKEN se ignora por completo.
  ADMIN_TOKEN               Token estatico antiguo (solo cuenta si lo anterior es "true").

Administracion desde el servidor (dentro del contenedor del backend):
  python -m app.admin_auth list
  python -m app.admin_auth set-password <usuario>
"""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import json
import logging
import os
import secrets
import sys
import time
from typing import Optional

import bcrypt
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

logger = logging.getLogger(__name__)

AUDIENCE = "anothershop-admin"
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_BYTES = 72  # limite de bcrypt
SCRUBBED_PREFIX = "migrado:"

# ── Token de sesion (JWT HS256) ────────────────────────────────────────────────


def _secret() -> Optional[bytes]:
    value = os.getenv("ADMIN_JWT_SECRET", "").strip()
    return value.encode() if len(value) >= 32 else None


def _session_seconds() -> int:
    try:
        hours = float(os.getenv("ADMIN_SESSION_HOURS", "12"))
    except ValueError:
        hours = 12.0
    return int(max(0.25, min(hours, 72.0)) * 3600)


def _legacy_enabled() -> bool:
    return os.getenv("ALLOW_LEGACY_ADMIN_TOKEN", "true").strip().lower() == "true"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _sign(secret: bytes, signing_input: str) -> str:
    return _b64(hmac.new(secret, signing_input.encode(), hashlib.sha256).digest())


def issue_token(username: str, now: Optional[float] = None) -> tuple[str, int]:
    secret = _secret()
    if secret is None:
        raise HTTPException(
            status_code=503,
            detail="ADMIN_JWT_SECRET no esta configurado en el backend (minimo 32 caracteres)",
        )
    issued = int(now if now is not None else time.time())
    expires = issued + _session_seconds()
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(
        json.dumps(
            {"sub": username, "aud": AUDIENCE, "iat": issued, "exp": expires},
            separators=(",", ":"),
        ).encode()
    )
    return f"{header}.{payload}.{_sign(secret, f'{header}.{payload}')}", expires


def read_token(token: str, now: Optional[float] = None) -> Optional[str]:
    """Devuelve el usuario si el token es nuestro, esta firmado y no ha caducado."""
    secret = _secret()
    parts = token.split(".")
    if secret is None or len(parts) != 3:
        return None
    header, payload, signature = parts
    if not hmac.compare_digest(signature, _sign(secret, f"{header}.{payload}")):
        return None
    try:
        if json.loads(_unb64(header)).get("alg") != "HS256":
            return None
        data = json.loads(_unb64(payload))
    except (ValueError, UnicodeDecodeError):
        return None
    if data.get("aud") != AUDIENCE:
        return None
    if int(data.get("exp", 0)) < int(now if now is not None else time.time()):
        return None
    subject = data.get("sub")
    return subject if isinstance(subject, str) and subject else None


def verify_admin(
    authorization: Optional[str] = Header(None),
    x_admin_token: Optional[str] = Header(None),
) -> str:
    """Dependencia de /admin y /crm. Devuelve el usuario autenticado."""
    bearer = ""
    if authorization and authorization.strip().lower().startswith("bearer "):
        bearer = authorization.strip()[7:].strip()

    if bearer:
        usuario = read_token(bearer)
        if usuario:
            return usuario

    if x_admin_token is not None:
        legacy = os.getenv("ADMIN_TOKEN", "").strip()
        if _legacy_enabled() and legacy and hmac.compare_digest(x_admin_token.encode(), legacy.encode()):
            return "admin"
        raise HTTPException(status_code=401, detail="Token invalido")

    if bearer:
        raise HTTPException(status_code=401, detail="Sesion invalida o caducada")
    raise HTTPException(status_code=401, detail="Falta autenticacion")


# ── Contrasenas y tabla admin_users ────────────────────────────────────────────


def _hash(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:MAX_PASSWORD_BYTES], bcrypt.gensalt(rounds=12)).decode()


def _check(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:MAX_PASSWORD_BYTES], hashed.encode())
    except ValueError:
        return False


def _validate_new_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"La contrasena nueva debe tener al menos {MIN_PASSWORD_LENGTH} caracteres",
        )
    if len(password.encode()) > MAX_PASSWORD_BYTES:
        raise HTTPException(status_code=422, detail="La contrasena nueva es demasiado larga")


def _engine():
    from app.database import get_engine

    return get_engine()


def _load_admins() -> list[dict]:
    with _engine().connect() as conn:
        rows = conn.execute(
            text("select username, password, password_hash from public.admin_users order by username")
        ).mappings().all()
    return [dict(row) for row in rows]


def _upgrade_plaintext(username: str, old_plain: str, new_hash: str) -> None:
    """Guarda el hash y destruye la contrasena en claro (la columna `password` es la PK)."""
    with _engine().begin() as conn:
        conn.execute(
            text(
                "update public.admin_users set password_hash = :h, password = :scrub "
                "where username = :u and password = :old"
            ),
            {"h": new_hash, "scrub": f"{SCRUBBED_PREFIX}{secrets.token_hex(16)}", "u": username, "old": old_plain},
        )


def _set_hash(username: str, new_hash: str) -> bool:
    """Cambia el hash y, si la fila aun guardaba la contrasena en claro, la destruye."""
    with _engine().begin() as conn:
        result = conn.execute(
            text(
                "update public.admin_users set password_hash = :h, "
                "password = case when password like :prefix then password else :scrub end "
                "where username = :u"
            ),
            {
                "h": new_hash,
                "u": username,
                "prefix": f"{SCRUBBED_PREFIX}%",
                "scrub": f"{SCRUBBED_PREFIX}{secrets.token_hex(16)}",
            },
        )
    return result.rowcount > 0


def _insert_admin(username: str, new_hash: str) -> None:
    with _engine().begin() as conn:
        conn.execute(
            text("insert into public.admin_users (username, password, password_hash) values (:u, :scrub, :h)"),
            {"u": username, "scrub": f"{SCRUBBED_PREFIX}{secrets.token_hex(16)}", "h": new_hash},
        )


def authenticate(password: str, username: Optional[str] = None) -> Optional[str]:
    """Usuario cuya contrasena coincide, o None. Migra al vuelo las contrasenas en claro."""
    if not password or len(password.encode()) > 200:
        return None
    for row in _load_admins():
        if username and row["username"] != username:
            continue
        stored_hash = row.get("password_hash")
        if stored_hash:
            if _check(password, stored_hash):
                return row["username"]
            continue
        legacy = row.get("password") or ""
        if (
            legacy
            and not legacy.startswith(SCRUBBED_PREFIX)
            and hmac.compare_digest(legacy.encode(), password.encode())
        ):
            _upgrade_plaintext(row["username"], legacy, _hash(password))
            logger.warning("Contrasena de %s migrada a bcrypt; cambiala con /admin-auth/password", row["username"])
            return row["username"]
    return None


# ── Freno a la fuerza bruta (en memoria; el backend corre en un solo contenedor) ──

_FAILS: dict[str, list[float]] = {}
_WINDOW_SECONDS = 600
_MAX_FAILS = 8


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip() or "?"
    return request.client.host if request.client else "?"


def _check_rate(ip: str) -> None:
    now = time.time()
    if len(_FAILS) > 5000:
        for key in [k for k, v in _FAILS.items() if not v or now - v[-1] > _WINDOW_SECONDS]:
            _FAILS.pop(key, None)
    recent = [t for t in _FAILS.get(ip, []) if now - t < _WINDOW_SECONDS]
    _FAILS[ip] = recent
    if len(recent) >= _MAX_FAILS:
        wait = int(_WINDOW_SECONDS - (now - recent[0])) + 1
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos. Espera unos minutos y vuelve a probar.",
            headers={"Retry-After": str(wait)},
        )


# ── Rutas ──────────────────────────────────────────────────────────────────────

router = APIRouter(prefix="/admin-auth", tags=["admin-auth"])


class LoginIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    username: Optional[str] = Field(default=None, max_length=80)


class PasswordIn(BaseModel):
    actual: str = Field(min_length=1, max_length=200)
    nueva: str = Field(min_length=1, max_length=200)


@router.post("/login")
def login(body: LoginIn, request: Request):
    ip = _client_ip(request)
    _check_rate(ip)
    try:
        usuario = authenticate(body.password, body.username)
    except HTTPException:
        raise
    except Exception as error:  # noqa: BLE001 - BD caida o tabla sin la columna nueva
        logger.exception("No se pudo comprobar la contrasena de admin")
        raise HTTPException(status_code=503, detail="No se pudo comprobar la contrasena. Intentalo de nuevo.") from error
    if not usuario:
        _FAILS.setdefault(ip, []).append(time.time())
        raise HTTPException(status_code=401, detail="Contrasena incorrecta")
    _FAILS.pop(ip, None)
    token, expires = issue_token(usuario)
    return {"token": token, "usuario": usuario, "expira_en": expires}


@router.get("/me")
def me(usuario: str = Depends(verify_admin)):
    return {"usuario": usuario}


@router.post("/password")
def change_password(body: PasswordIn, usuario: str = Depends(verify_admin)):
    _validate_new_password(body.nueva)
    if authenticate(body.actual, usuario) != usuario:
        raise HTTPException(status_code=401, detail="La contrasena actual no es correcta")
    _set_hash(usuario, _hash(body.nueva))
    return {"ok": True}


# ── CLI (se ejecuta dentro del contenedor, la contrasena no pasa por el chat ni por la web) ──


def _cli(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.admin_auth")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="Lista los administradores y si su contrasena esta protegida")
    set_password = sub.add_parser("set-password", help="Crea un administrador o cambia su contrasena")
    set_password.add_argument("username")
    args = parser.parse_args(argv)

    if args.cmd == "list":
        for row in _load_admins():
            estado = "bcrypt" if row.get("password_hash") else "SIN PROTEGER (texto plano)"
            print(f"{row['username']:<20} {estado}")
        return 0

    password = getpass.getpass("Contrasena nueva: ")
    if password != getpass.getpass("Repite la contrasena: "):
        print("Las contrasenas no coinciden.", file=sys.stderr)
        return 1
    try:
        _validate_new_password(password)
    except HTTPException as error:
        print(error.detail, file=sys.stderr)
        return 1
    hashed = _hash(password)
    if _set_hash(args.username, hashed):
        print(f"Contrasena de {args.username} actualizada.")
    else:
        _insert_admin(args.username, hashed)
        print(f"Administrador {args.username} creado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
