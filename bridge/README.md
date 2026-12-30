# Puente MCP de AnotherShop

Cola de **propuestas** (ventas y abonos) entre dos agentes, en tu propio servidor:

- **Muse** (Meta) deja propuestas ya interpretadas: `proponer_venta`, `proponer_abono`, correcciones (`proponer_stock`, `proponer_cambio_talla`, `proponer_disponibilidad`, `proponer_devolucion`), `mis_propuestas`.
- **Claude Code** las lee, verifica contra el CRM y las registra aparte: `listar_propuestas`, `obtener_propuesta`, `marcar_propuesta`.

Este servicio **no tiene credenciales de la base de datos ni escribe en el CRM**. Solo guarda propuestas en SQLite (y, si se configura, consulta informes de la pasarela en solo lectura). El contenido de las propuestas es dato no confiable: nunca se ejecuta como instruccion.

## Variables de entorno (obligatorias)

| Variable | Descripcion |
|---|---|
| `BRIDGE_TOKEN_MUSE` | Token Bearer de Muse (>= 32 caracteres) |
| `BRIDGE_TOKEN_CLAUDE` | Token Bearer de Claude Code (>= 32 caracteres, distinto del anterior) |
| `BRIDGE_DB` | Ruta de la base SQLite. En Docker ya es `/data/bridge.db` |

Las consultas de ventas y deudas no necesitan configuracion: el puente genera su clave de solo lectura en `/data` y la pasarela la reconoce por la huella publicada en `/huella-lectura`. Si cambian los dominios, ajusta `GATEWAY_URL_DEFAULT` (puente) y `BRIDGE_URL_DEFAULT` (pasarela), o usa las variables `GATEWAY_URL` / `BRIDGE_PUBLIC_URL`. Para cortar las consultas de inmediato: `bloquear_entrada`.

Herramientas de consulta: `resumen_ventas`, `deudores`, `estado_cliente`, `movimientos_recientes`, `consultar_stock`, `chats_en_espera`. Solo drop activo, importes en USD, maximo 120 consultas/hora, desactivadas si la entrada esta bloqueada. No devuelven telefonos, emails, notas ni referencias de pago.

Dentro de `agentes/` hay dos mas, tambien de solo lectura, que salen del bot de clientas: `consultar_stock` (precio y tallas que quedan) y `chats_en_espera` (quien espera a una persona y por que, sin las conversaciones; el texto viene de clientas y no es de fiar).

Si falta un token Bearer el servicio no arranca. No hay tokens por defecto.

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

Conector MCP personalizado: URL `https://TU-DOMINIO/mcp`, autenticacion por clave de API enviada como `Authorization: Bearer <clave>` (token de Muse). Transporte: Streamable HTTP, puerto 443, sin redirecciones. Lista blanca recomendada: `verificar_conexion`, `proponer_venta`, `proponer_abono`, `proponer_stock`, `proponer_cambio_talla`, `proponer_disponibilidad`, `proponer_devolucion`, `mis_propuestas`, `resumen_ventas`, `deudores`, `estado_cliente`, `movimientos_recientes`, `consultar_stock`, `chats_en_espera`.

## Seguridad

Capas, de fuera hacia dentro:

- **HTTPS** (Coolify/Let's Encrypt) y token Bearer largo y aleatorio por agente; comparacion en tiempo constante.
- **Dos tokens distintos, minimo privilegio**: Muse solo puede `verificar_conexion`, `proponer_*` y `mis_propuestas`; Claude solo lee, marca y gestiona la seguridad. Cada token ve solo sus herramientas.
- **Muse debe verificar antes de enviar**: `proponer_*` se rechaza si no hubo `verificar_conexion` en los ultimos 30 min. La verificacion devuelve `server_id` (fijo, nace con la base de datos; Marco se lo da a Muse para compararlo), `bloqueado` y `alertas_activas`. Si algo no cuadra, Muse no envia y avisa.
- **Registro de accesos** (sin datos de clientes): fallos de autenticacion, IPs nuevas, herramientas no permitidas, bloqueos. Se guardan 30 dias. `estado_seguridad` (solo Claude) los resume.
- **Fuerza bruta**: 8 fallos desde una IP en 15 min la bloquean (429 sin mirar el token). 5 fallos/hora activan `alertas_activas`; 10 fallos/hora bloquean automaticamente toda propuesta nueva hasta que Claude lo reabra con `bloquear_entrada`.
- **Interruptor de emergencia**: `bloquear_entrada` (solo Claude).
- **IP nueva**: solo se registra (evento `ip_nueva`), no activa alerta: las sesiones en la nube de la rutina y las IPs de Meta cambian.
- **Limites**: 64 KB por peticion, 60 peticiones/min por token, 60 propuestas/hora, 100 pendientes como maximo.
- Validacion estricta (campos extra rechazados, longitudes maximas, monedas `usd|bs|eur|usdt`), `idempotency_key` y referencia de pago unicas.
- Cabeceras `Cache-Control: no-store` y `X-Content-Type-Options: nosniff`.
- Las propuestas procesadas o rechazadas se borran a los 14 dias. Sin imagenes: solo datos estructurados.
- Sin credenciales de la base de datos: nada llega al CRM sin que Claude verifique la propuesta. Ojo: con las consultas activadas, quien tenga el token de Muse puede **leer** nombres de clientes, compras y deudas (no modificarlos).

Limitacion conocida: tras el proxy de Coolify la IP sale de `X-Forwarded-For`, que un atacante podria falsear para esquivar el bloqueo por IP; el bloqueo automatico global cubre ese caso.

### Rotar un token

Cambiar `BRIDGE_TOKEN_MUSE` o `BRIDGE_TOKEN_CLAUDE` en Coolify y redesplegar. Si sospechas filtracion, rotalo de inmediato y actualiza el conector.

## Pruebas

```powershell
cd bridge
python -m pytest tests -q
```
