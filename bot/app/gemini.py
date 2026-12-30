"""Usar Gemini con la misma forma de llamada que el cliente de Anthropic.

Asi el bucle y las comprobaciones de `cerebro.py` son los mismos con cualquiera de los dos.
"""
from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any, Callable

import httpx

log = logging.getLogger(__name__)

BASE = "https://generativelanguage.googleapis.com/v1beta/models"
# El primero es el habitual; el segundo entra si el primero esta saturado o sin cupo.
MODELOS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
REINTENTABLES = {429, 500, 502, 503, 504}


def _pedir(url: str, clave: str, cuerpo: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    # Lo normal es 1 s: si tarda mucho, sale antes a cuenta probar con el otro modelo.
    r = httpx.post(url, json=cuerpo, headers={"x-goog-api-key": clave}, timeout=9)
    return r.status_code, r.json() if r.status_code == 200 else {}


class ClienteGemini:
    def __init__(self, clave: str, pedir: Callable[..., tuple[int, dict[str, Any]]] = _pedir) -> None:
        self.clave = clave
        self.pedir = pedir
        self.messages = SimpleNamespace(create=self.create)

    def create(self, *, model: str, max_tokens: int, system: str, tools: list[dict[str, Any]],
               messages: list[dict[str, Any]], **_: Any) -> SimpleNamespace:
        cuerpo = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": _turnos(messages),
            "tools": [{"functionDeclarations": [
                {"name": t["name"], "description": t["description"], "parametersJsonSchema": t["input_schema"]}
                for t in tools]}],
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        propios = [model] if model.startswith("gemini") else []
        fallo = ""
        for modelo in dict.fromkeys(propios + list(MODELOS)):
            try:
                estado, datos = self.pedir(f"{BASE}/{modelo}:generateContent", self.clave, cuerpo)
            except httpx.TransportError as error:
                fallo = type(error).__name__
            else:
                if estado == 200:
                    return _respuesta(datos)
                fallo = f"HTTP {estado}"
                if estado not in REINTENTABLES:
                    break
            log.warning("Gemini %s: %s", modelo, fallo)
        raise RuntimeError(f"Gemini no respondio: {fallo}")


def _turnos(mensajes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    nombres: dict[str, tuple[str, bool]] = {}  # id de la llamada -> (herramienta, el id lo puso Gemini)
    turnos: list[dict[str, Any]] = []
    for m in mensajes:
        rol = "model" if m["role"] == "assistant" else "user"
        contenido = m["content"]
        partes: list[dict[str, Any]] = []
        if isinstance(contenido, str):
            partes.append({"text": contenido})
        else:
            for bloque in contenido:
                if isinstance(bloque, dict):  # resultado de una herramienta
                    nombre, con_id = nombres[bloque["tool_use_id"]]
                    clave = "error" if bloque.get("is_error") else "result"
                    respuesta = {"name": nombre, "response": {clave: bloque["content"]}}
                    if con_id:
                        respuesta["id"] = bloque["tool_use_id"]
                    partes.append({"functionResponse": respuesta})
                else:
                    if bloque.type == "tool_use":
                        nombres[bloque.id] = (bloque.name, "id" in bloque.raw["functionCall"])
                    # Se devuelve tal cual llego: Gemini exige su `thoughtSignature`.
                    partes.append(bloque.raw)
        if turnos and turnos[-1]["role"] == rol:
            turnos[-1]["parts"] += partes
        else:
            turnos.append({"role": rol, "parts": partes})
    return turnos


def _respuesta(datos: dict[str, Any]) -> SimpleNamespace:
    candidatos = datos.get("candidates") or []
    if not candidatos:
        return SimpleNamespace(stop_reason="bloqueado", content=[])
    partes = (candidatos[0].get("content") or {}).get("parts") or []
    bloques = []
    for i, parte in enumerate(partes):
        llamada = parte.get("functionCall")
        if llamada:
            bloques.append(SimpleNamespace(type="tool_use", name=llamada["name"], input=llamada.get("args") or {},
                                           id=llamada.get("id") or f"llamada-{id(parte)}-{i}", raw=parte))
        elif "text" in parte and not parte.get("thought"):
            bloques.append(SimpleNamespace(type="text", text=parte["text"], raw=parte))
        else:
            bloques.append(SimpleNamespace(type="otro", raw=parte))
    if any(b.type == "tool_use" for b in bloques):
        motivo = "tool_use"
    else:
        fin = str(candidatos[0].get("finishReason", ""))
        motivo = "end_turn" if fin == "STOP" else fin.lower()
    return SimpleNamespace(stop_reason=motivo, content=bloques)
