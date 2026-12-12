"""Drop activo del CRM.

Un "drop" es una tanda de producto. Cada venta y cada abono quedan etiquetados
con el drop en el que ocurrieron (columna `drop_nombre`, migracion 016).

Los saldos, las deudas y los totales del dashboard solo cuentan el drop activo.
Los drops anteriores quedan archivados: se pueden consultar (boton "Historial
Drop 1" en Clientes) pero no suman.

Para abrir el Drop 3 basta con cambiar la variable de entorno DROP_ACTIVO en el
despliegue. No hace falta tocar la base de datos ni el codigo: las ventas y los
abonos nuevos heredan el valor nuevo y los del Drop 2 quedan archivados solos.
"""

from __future__ import annotations

import os

DROP_POR_DEFECTO = "Drop 2"


def drop_activo() -> str:
    """Nombre del drop que cuenta para saldos y totales."""
    return os.getenv("DROP_ACTIVO", "").strip() or DROP_POR_DEFECTO


def normalizar_drop(valor: object) -> str:
    """Limpia un nombre de drop que llega de fuera (query string, body)."""
    texto = str(valor or "").strip()
    return texto[:60]
