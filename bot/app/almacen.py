"""Registro local de conversaciones (SQLite). Contiene telefonos y textos: privado."""
from __future__ import annotations

import re
import sqlite3
import threading
import time
from typing import Any

ESQUEMA = """
create table if not exists mensajes (
  id integer primary key autoincrement, wamid text unique, telefono text not null,
  autor text not null check (autor in ('clienta','bot','persona')),
  texto text not null, creado real not null, media_id text not null default '');
create index if not exists mensajes_tel on mensajes (telefono, id);
create table if not exists conversaciones (
  telefono text primary key, nombre text not null default '',
  esperando integer not null default 0, motivo text not null default '', ultimo real not null);
create table if not exists consultas (nombre text not null, creado real not null);
create table if not exists ajustes (clave text primary key, valor text not null);
"""


# Asi se guarda lo que no es texto: "[tipo] pie de foto".
ADJUNTO = re.compile(r"^\[(image|document|audio|video|sticker|location|contacts|order|unsupported)\]")


class Almacen:
    def __init__(self, ruta: str) -> None:
        self.db = sqlite3.connect(ruta, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock, self.db:
            self.db.executescript(ESQUEMA)

    def _filas(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        with self.lock, self.db:
            return [dict(f) for f in self.db.execute(sql, args).fetchall()]

    def entrada(self, wamid: str, telefono: str, nombre: str, texto: str, media_id: str = "") -> int | None:
        """Guarda un mensaje de clienta. None si Meta lo esta repitiendo."""
        ahora = time.time()
        with self.lock, self.db:
            cur = self.db.execute(
                "insert or ignore into mensajes (wamid, telefono, autor, texto, creado, media_id) "
                "values (?,?,'clienta',?,?,?)",
                (wamid, telefono, texto, ahora, media_id))
            if not cur.rowcount:
                return None
            self.db.execute(
                "insert into conversaciones (telefono, nombre, ultimo) values (?,?,?) "
                "on conflict(telefono) do update set nombre=excluded.nombre, ultimo=excluded.ultimo",
                (telefono, nombre, ahora))
            return cur.lastrowid

    def eco(self, wamid: str, telefono: str, texto: str, media_id: str = "") -> None:
        """Lo que se contesta desde la app de WhatsApp Business: esa conversacion la lleva una persona."""
        ahora = time.time()
        with self.lock, self.db:
            cur = self.db.execute(
                "insert or ignore into mensajes (wamid, telefono, autor, texto, creado, media_id) "
                "values (?,?,'persona',?,?,?)", (wamid, telefono, texto, ahora, media_id))
            if not cur.rowcount:
                return
            self.db.execute(
                "insert into conversaciones (telefono, esperando, motivo, ultimo) values (?,1,?,?) "
                "on conflict(telefono) do update set esperando=1, motivo=excluded.motivo, ultimo=excluded.ultimo",
                (telefono, "la atiendes desde el movil", ahora))

    def salida(self, telefono: str, autor: str, texto: str) -> None:
        self._filas("insert into mensajes (telefono, autor, texto, creado) values (?,?,?,?)",
                    telefono, autor, texto, time.time())

    def hay_mas_nuevo(self, telefono: str, id_: int) -> bool:
        return bool(self._filas("select 1 from mensajes where telefono=? and autor='clienta' and id>? limit 1",
                                telefono, id_))

    def adjunto_sin_contestar(self, telefono: str, segundos: float = 300) -> str:
        """Tipo del ultimo archivo de la rafaga que aun no tiene respuesta, o vacio."""
        filas = self._filas(
            "select texto from mensajes where telefono=? and autor='clienta' and creado>=? and id > "
            "coalesce((select max(id) from mensajes where telefono=? and autor<>'clienta'), 0) order by id desc",
            telefono, time.time() - segundos, telefono)
        for fila in filas:
            tipo = ADJUNTO.match(fila["texto"])
            if tipo:
                return tipo.group(1)
        return ""

    def historial(self, telefono: str, limite: int = 12) -> list[dict[str, str]]:
        filas = self._filas("select autor, texto from mensajes where telefono=? order by id desc limit ?",
                            telefono, limite)
        return [{"role": "user" if f["autor"] == "clienta" else "assistant", "content": f["texto"]}
                for f in reversed(filas)]

    def conversacion(self, telefono: str) -> dict[str, Any] | None:
        filas = self._filas("select * from conversaciones where telefono=?", telefono)
        return filas[0] if filas else None

    def mensajes(self, telefono: str, limite: int = 50) -> list[dict[str, Any]]:
        return list(reversed(self._filas(
            "select autor, texto, creado, media_id from mensajes where telefono=? order by id desc limit ?",
            telefono, limite)))

    def tiene_archivo(self, media_id: str) -> bool:
        return bool(media_id) and bool(self._filas("select 1 from mensajes where media_id=? limit 1", media_id))

    def conversaciones(self, limite: int = 100) -> list[dict[str, Any]]:
        """Las que esperan a una persona primero; luego, las mas recientes."""
        return self._filas(
            "select c.telefono, c.nombre, c.esperando, c.motivo, m.autor, m.texto, m.creado as ultimo "
            "from conversaciones c join mensajes m on m.id = "
            "(select max(id) from mensajes where telefono = c.telefono) "
            "order by (c.esperando and m.autor <> 'persona') desc, m.creado desc limit ?", limite)

    def esperar(self, telefono: str, motivo: str) -> None:
        self._filas("update conversaciones set esperando=1, motivo=? where telefono=?", motivo[:300], telefono)

    def segundos_desde_salida(self, telefono: str) -> float:
        """Tiempo desde lo ultimo que se le contesto (bot o persona)."""
        fila = self._filas("select max(creado) t from mensajes where telefono=? and autor<>'clienta'", telefono)[0]
        return time.time() - (fila["t"] or time.time())

    def liberar(self, telefono: str) -> None:
        self._filas("update conversaciones set esperando=0, motivo='' where telefono=?", telefono)

    def pendientes(self) -> list[dict[str, Any]]:
        return self._filas("select telefono, nombre, motivo, ultimo from conversaciones where esperando=1 order by ultimo")

    def consultada(self, nombres: list[str]) -> None:
        for nombre in set(nombres):
            self._filas("insert into consultas values (?,?)", nombre, time.time())

    def pausado(self) -> bool:
        return bool(self._filas("select 1 from ajustes where clave='pausa' and valor='1'"))

    def pausar(self, activa: bool) -> None:
        self._filas("insert or replace into ajustes values ('pausa', ?)", "1" if activa else "0")

    def resumen(self, horas: int) -> dict[str, Any]:
        """Solo cifras y nombres del catalogo: ningun texto de clientas ni telefonos."""
        desde = time.time() - horas * 3600
        cuenta = {f["autor"]: f["n"] for f in self._filas(
            "select autor, count(*) n from mensajes where creado>=? group by autor", desde)}
        clientas = self._filas(
            "select count(distinct telefono) n from mensajes where autor='clienta' and creado>=?", desde)[0]["n"]
        return {
            "horas": horas,
            "clientas": clientas,
            "recibidos": cuenta.get("clienta", 0),
            "respondidos_bot": cuenta.get("bot", 0),
            "respondidos_persona": cuenta.get("persona", 0),
            "esperando_a_una_persona": len(self.pendientes()),
            "prendas_mas_consultadas": self._filas(
                "select nombre as prenda, count(*) as veces from consultas where creado>=? "
                "group by nombre order by veces desc limit 10", desde),
            "bot_en_pausa": self.pausado(),
        }
