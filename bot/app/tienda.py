"""Datos de la tienda para el bot: catalogo con stock, tasas y metodos de pago.

Usa los mismos endpoints publicos que la web (/api/catalog, /api/checkout/*),
asi que el bot no necesita credenciales de la base de datos y nunca ve costes,
clientas ni deudas. Todas las cuentas de dinero se hacen aqui, no en el modelo.
"""
from __future__ import annotations

import logging
import os
import statistics
import threading
import time
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Callable

import httpx

log = logging.getLogger(__name__)

# Anuncios P2P de Binance. No es una API documentada: si cambia, se usa TASA_USDT_BS.
BINANCE_P2P = "https://p2p.binance.com/bapi/c2c/v2/friendly/c2c/adv/search"


# El catalogo guarda las marcas abreviadas; las clientas las escriben enteras.
MARCAS = {"A&F": "abercrombie fitch", "HCO": "hollister", "MNG": "mango", "P&B": "pull bear", "LFTS": "lefties"}


class TiendaError(RuntimeError):
    """No se pudo leer un dato de la tienda. El bot debe pasar la conversacion."""


def _norm(texto: str) -> str:
    base = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in base if not unicodedata.combining(c)).lower()


def _q2(valor: Any) -> float:
    return float(Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _raiz(palabra: str) -> str:
    """Quita el plural para que 'vestidos' encuentre 'vestido'."""
    if len(palabra) > 4 and palabra.endswith("es") and palabra[-3] not in "aeiou":
        return palabra[:-2]
    return palabra[:-1] if len(palabra) > 3 and palabra.endswith("s") else palabra


class Tienda:
    def __init__(self, api_url: str = "", pedir: Callable[..., Any] | None = None) -> None:
        self.api_url = (api_url or os.getenv("TIENDA_API_URL", "")).rstrip("/")
        self._pedir = pedir or self._http
        self._cache: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _http(url: str, cuerpo: dict | None = None) -> Any:
        with httpx.Client(timeout=10) as cliente:
            r = cliente.post(url, json=cuerpo) if cuerpo else cliente.get(url)
            r.raise_for_status()
            return r.json()

    def _leer(self, clave: str, segundos: int, cargar: Callable[[], Any]) -> Any:
        with self._lock:
            guardado = self._cache.get(clave)
        if guardado and time.monotonic() - guardado[0] < segundos:
            return guardado[1]
        try:
            valor = cargar()
        except Exception as error:  # noqa: BLE001 - sin dato fresco no se contesta
            log.warning("No se pudo leer %s: %s", clave, type(error).__name__)
            raise TiendaError(clave) from error
        with self._lock:
            self._cache[clave] = (time.monotonic(), valor)
        return valor

    def _api(self, ruta: str) -> Any:
        if not self.api_url:
            raise RuntimeError("falta TIENDA_API_URL")
        return self._pedir(self.api_url + ruta)

    # ------------------------------------------------------------------ tasas
    def _usdt(self, bcv_usd: float) -> float | None:
        manual = float(os.getenv("TASA_USDT_BS", "0") or 0)
        if manual > 0:
            return manual

        def cargar() -> float:
            datos = self._pedir(BINANCE_P2P, {
                "asset": "USDT", "fiat": "VES", "tradeType": "BUY",
                "page": 1, "rows": 10, "payTypes": [],
            })
            precios = [float(a["adv"]["price"]) for a in datos["data"]]
            mediana = statistics.median(precios)
            # Un valor disparatado es peor que no dar la tasa.
            if not 0.8 * bcv_usd <= mediana <= 3 * bcv_usd:
                raise ValueError("tasa USDT fuera de rango")
            return mediana

        try:
            return self._leer("usdt", 600, cargar)
        except TiendaError:
            return None

    def tasas(self) -> dict[str, Any]:
        datos = self._leer("tasas", 300, lambda: self._api("/api/checkout/tasas"))
        usdt = self._usdt(float(datos["usd"]))
        return {
            "bs_por_dolar_tienda": _q2(datos["aplicada"]),
            "bs_por_dolar_bcv": _q2(datos["usd"]),
            "bs_por_euro_bcv": _q2(datos["eur"]),
            "bs_por_usdt": _q2(usdt) if usdt else None,
            "fecha": datos.get("fecha"),
            "desactualizada": bool(datos.get("stale")),
        }

    def precios(self, usd: float) -> dict[str, Any]:
        t = self.tasas()
        dolar = Decimal(str(usd))

        def por(tasa: float | None) -> float | None:
            return _q2(dolar * Decimal(str(tasa))) if tasa else None

        return {
            "usd": _q2(dolar),
            "usdt": _q2(dolar),
            "euros": _q2(dolar * Decimal(str(t["bs_por_dolar_bcv"])) / Decimal(str(t["bs_por_euro_bcv"]))),
            "bs_tasa_tienda": por(t["bs_por_dolar_tienda"]),
            "bs_tasa_euro_bcv": por(t["bs_por_euro_bcv"]),
            "bs_tasa_usdt": por(t["bs_por_usdt"]),
            "tasa_desactualizada": t["desactualizada"],
        }

    # --------------------------------------------------------------- catalogo
    def _catalogo(self) -> list[dict[str, Any]]:
        def cargar() -> list[dict[str, Any]]:
            prendas = []
            for p in self._api("/api/catalog")["productos"]:
                color = p.get("variante_color") or ""
                stock = p.get("variante_tallas") or {}
                prendas.append({
                    "clave": f"{p['id']}|{color}",
                    "nombre": p["nombre"],
                    "color": color,
                    "marca": p.get("marca") or "",
                    "categoria": p.get("categoria") or "",
                    "genero": p.get("genero") or "",
                    "ref": p.get("ref") or "",
                    "precio": float(p.get("precio") or 0),
                    "publicada": bool(p.get("disponible")),
                    "tallas_con_stock": [t for t, n in stock.items() if n > 0],
                    "tallas": list(p.get("tallas") or []),
                    "descripcion": (p.get("descripcion") or "").strip().rstrip("."),
                    "foto": next((u for u in [p.get("imagen"), *(p.get("imagenes") or [])] if u), ""),
                })
            return prendas

        return self._leer("catalogo", 60, cargar)

    def prendas(self) -> list[dict[str, Any]]:
        return self._catalogo()

    def _ficha(self, p: dict[str, Any]) -> dict[str, Any]:
        if not p["publicada"]:
            estado = "agotada"
        elif p["tallas_con_stock"]:
            estado = "disponible"
        else:
            # La web la muestra a la venta pero no hay unidades apuntadas.
            estado = "por_confirmar"
        return {
            **{k: p[k] for k in ("clave", "nombre", "color", "marca", "categoria", "genero")},
            "estado": estado,
            "tallas_con_stock": p["tallas_con_stock"] if p["publicada"] else [],
            "precio": self.precios(p["precio"]) if p["precio"] > 0 else None,
        }

    def foto(self, clave: str) -> dict[str, str] | None:
        """Foto de una prenda con su pie ya escrito (las cifras salen de aqui, no del modelo)."""
        p = next((p for p in self._catalogo() if p["clave"] == clave), None)
        if not p or not p["foto"]:
            return None
        if not p["publicada"]:
            estado = "agotada"
        elif p["tallas_con_stock"]:
            estado = "talla " + ", ".join(p["tallas_con_stock"])
        else:
            estado = "talla por confirmar"
        partes = [p["nombre"] + (f" ({p['color']})" if p["color"] else ""),
                  f"${p['precio']:g}" if p["precio"] > 0 else "", estado]
        return {"url": p["foto"], "pie": " · ".join(x for x in partes if x)}

    def buscar(self, texto: str, talla: str = "", limite: int = 8) -> dict[str, Any]:
        palabras = [_raiz(w) for w in _norm(texto).split() if len(w) > 1]
        talla = talla.strip().upper()
        puntuadas = []
        for p in self._catalogo():
            if talla and talla not in [t.upper() for t in p["tallas_con_stock"]]:
                continue
            campos = _norm(" ".join(p[k] for k in ("nombre", "color", "marca", "categoria", "genero", "ref")) + " " + MARCAS.get(p["marca"], ""))
            aciertos = sum(w in campos for w in palabras)
            if palabras and not aciertos:
                continue
            puntuadas.append((aciertos, p["publicada"] and bool(p["tallas_con_stock"]), p))
        puntuadas.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return {
            "total_encontradas": len(puntuadas),
            "prendas": [self._ficha(p) for _, _, p in puntuadas[:limite]],
        }

    def cotizar(self, prendas: list[dict[str, Any]]) -> dict[str, Any]:
        indice = {p["clave"]: p for p in self._catalogo()}
        total, lineas = Decimal("0"), []
        for item in prendas:
            p = indice.get(item["clave"])
            cantidad = int(item["cantidad"])
            if p is None or p["precio"] <= 0 or not 1 <= cantidad <= 20:
                raise ValueError(f"prenda o cantidad no valida: {item['clave']}")
            total += Decimal(str(p["precio"])) * cantidad
            lineas.append({"nombre": p["nombre"], "color": p["color"], "cantidad": cantidad})
        return {"lineas": lineas, "total": self.precios(float(total))}

    def metodos_de_pago(self) -> Any:
        return self._leer("metodos", 300, lambda: self._api("/api/checkout/metodos"))["metodos"]
