"""Catalogo para Meta (Commerce Manager): una lista CSV que Meta lee sola de vez en cuando.

Sale del mismo catalogo publico que la web. Solo entran las prendas que se pueden
comprar hoy; las fotos se sirven en JPEG cuadrado porque Meta no admite AVIF ni WebP.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from typing import Any

from .tienda import MARCAS

COLUMNAS = ("id", "title", "description", "availability", "condition", "price", "link", "image_link",
            "brand", "size", "color", "item_group_id")
ORDEN_TALLAS = ("XXS", "XS", "S", "M", "L", "XL", "XXL")


def identificador(prenda: dict[str, Any]) -> str:
    """El id de la prenda, mas el color si lo tiene (cada color es un articulo)."""
    color = unicodedata.normalize("NFKD", prenda["color"]).encode("ascii", "ignore").decode().lower()
    color = re.sub(r"[^a-z0-9]+", "-", color).strip("-")
    return f"{prenda['clave'].split('|')[0]}-{color}".rstrip("-")


def en_venta(prendas: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {identificador(p): p for p in prendas
            if p["publicada"] and p["tallas_con_stock"] and p["precio"] > 0 and p["foto"]}


def csv_de(articulos: dict[str, dict[str, Any]], base: str, web: str) -> str:
    salida = io.StringIO()
    escritor = csv.DictWriter(salida, COLUMNAS)
    escritor.writeheader()
    for id_, p in articulos.items():
        nombre = p["nombre"].capitalize()
        marca = MARCAS.get(p["marca"], p["marca"]).title() or "Another NPC Shop"
        tallas = ", ".join(sorted(p["tallas_con_stock"],
                                  key=lambda t: ORDEN_TALLAS.index(t) if t in ORDEN_TALLAS else len(ORDEN_TALLAS)))
        descripcion = p["descripcion"] if len(p["descripcion"]) > 3 else nombre  # hay fichas con una letra suelta
        prenda = p["clave"].split("|")[0]
        version = hashlib.sha256(p["foto"].encode()).hexdigest()[:8]  # si cambia la foto, Meta la vuelve a pedir
        escritor.writerow({
            "id": id_,
            "title": f"{nombre} · {p['color']}"[:200] if p["color"] else nombre[:200],
            "description": f"{descripcion}. Talla disponible: {tallas}."[:5000],
            "availability": "in stock",
            "condition": "new",
            "price": f"{p['precio']:.2f} USD",
            "link": f"{web}/producto/{prenda}",
            "image_link": f"{base}/wa/foto/{id_}.jpg?v={version}",
            "brand": marca[:100],
            "size": tallas,
            "color": p["color"],
            "item_group_id": prenda,
        })
    return salida.getvalue()
