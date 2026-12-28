# Pasarela del agente (CRM por HTTPS)

El entorno en la nube de la rutina de Claude no permite conexiones directas a Postgres, y darle SQL libre a un agente que lee texto de otro agente seria demasiado poder. Esta pasarela expone **solo** lo necesario, con las comprobaciones duras en el servidor:

- Lectura: prenda, busqueda de cliente (tolerante a acentos/parecidos), resumen de cliente, referencia de pago, registro de una propuesta.
- Informes (`/v1/reportes/resumen|deudores|cliente|movimientos`, ver `reportes.py`): solo lectura, sin telefonos, emails, notas ni referencias.
- Escritura: crear cliente, registrar venta, registrar abono. Todo con la etiqueta `puente:<id>` (idempotente) y usuario `claude`.
- Limites: precio entre 50 % y 150 % del catalogo, prenda agotada o repetida, referencia de pago duplicada, importes maximos, clientes parecidos, 120 peticiones/min, 32 KB por peticion.
- Se conecta con el rol restringido `ai_ops` (sin DELETE ni tablas de administracion); todo queda en `public.audit_log`.

## Despliegue (Coolify)
- Build pack Dockerfile, **base directory `/`**, Dockerfile `/agent_gateway/Dockerfile`, puerto 8080.
- Variables: `SUPABASE_DATABASE_URL` (rol `ai_ops`) y `AGENT_GATEWAY_TOKEN` (>= 32 caracteres). La clave de lectura del puente (solo GET a `/v1/reportes/*`) no se configura: se comprueba contra `<puente>/huella-lectura`. `BRIDGE_PUBLIC_URL` permite cambiar la direccion del puente.

## Pruebas
```
cd agent_gateway && python -m pytest tests -q
```
