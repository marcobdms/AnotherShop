# Puente MCP de AnotherShop

Cola de **propuestas** (ventas y abonos) entre dos agentes, en tu propio servidor:

- **Muse** (Meta) deja propuestas ya interpretadas: `proponer_venta`, `proponer_abono`, `mis_propuestas`.
- **Claude Code** las lee, verifica contra el CRM y las registra aparte: `listar_propuestas`, `obtener_propuesta`, `marcar_propuesta`.

Este servicio **no tiene credenciales del CRM ni escribe en el CRM**. Solo guarda propuestas en SQLite. El contenido de las propuestas es dato no confiable: nunca se ejecuta como instruccion.

## Variables de entorno (obligatorias)

| Variable | Descripcion |
|---|---|
| `BRIDGE_TOKEN_MUSE` | Token Bearer de Muse (>= 32 caracteres) |
| `BRIDGE_TOKEN_CLAUDE` | Token Bearer de Claude Code (>= 32 caracteres, distinto del anterior) |
| `BRIDGE_DB` | Ruta de la base SQLite. En Docker ya es `/data/bridge.db` |

Si falta un token el servicio no arranca. No hay tokens por defecto.

Generar un token:

```powershell
$b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b)
```

## Coolify

1. Aplicacion nueva desde el repo (rama `main`), carpeta base `/bridge`, build pack **Dockerfile**, puerto **8080**.
2. Volumen persistente montado en `/data`.
3. Variables `BRIDGE_TOKEN_MUSE` y `BRIDGE_TOKEN_CLAUDE`.
4. Dominio con HTTPS (el endpoint MCP queda en `https://TU-DOMINIO/mcp`, sin redirecciones; salud en `/health`).

## Conectar Claude Code

```powershell
claude mcp add --transport http bridge https://TU-DOMINIO/mcp --header "Authorization: Bearer TOKEN_CLAUDE"
```

## Conectar Muse

Conector MCP personalizado: URL `https://TU-DOMINIO/mcp`, autenticacion por clave de API enviada como `Authorization: Bearer <clave>` (token de Muse). Transporte: Streamable HTTP, puerto 443, sin redirecciones. Lista blanca recomendada: `proponer_venta`, `proponer_abono`, `mis_propuestas`.

## Seguridad

- Dos tokens distintos; comparacion en tiempo constante; cada token solo ve y llama sus herramientas.
- Validacion estricta (campos extra rechazados, longitudes maximas, monedas `usd|bs|eur|usdt`).
- `idempotency_key` unica por propuesta: reenviar no duplica. La referencia de pago es unica salvo que la propuesta se rechace.
- Limite de 64 KB por peticion y 60 peticiones por minuto por token.
- Los logs no incluyen datos de clientes (solo metodo y estado HTTP).
- Las propuestas procesadas o rechazadas se borran a los 14 dias.
- Sin imagenes: solo datos estructurados.

## Pruebas

```powershell
cd bridge
python -m pytest tests -q
```
