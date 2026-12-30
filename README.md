# Another NPC Shop

Monorepo privado de la tienda. Contiene:

- `frontend/`: storefront publico en React/Vite.
- `crm-frontend/`: panel privado CRM/admin general.
- `backend/`: API FastAPI para catalogo, admin, CRM y Storage.
- `bridge/`: puente MCP entre Muse (agente de WhatsApp) y la rutina de Claude. Ver "Automatizacion de ventas".
- `agent_gateway/`: pasarela HTTPS estrecha por la que la rutina en la nube lee y escribe en el CRM.
- `bot/`: bot de WhatsApp que contesta dudas de clientas, con pagina para responder desde el movil. Ver `bot/README.md`.
- `agentes/`: un solo servicio en Coolify que junta `bridge/`, `agent_gateway/` y `bot/` (Dockerfile y reparto por ruta: `/v1/*` pasarela, `/wa/*`, `/panel` y `/admin/*` bot, el resto puente). El codigo de cada uno sigue en su carpeta.
- Las copias se hacen en el repo privado `anothershop-copias`.
- `ios/`: cliente iOS en desarrollo.

> El repositorio es **publico**: nunca se suben claves, tokens, cadenas de conexion ni la carpeta `privado/` (esta excluida de git).

## Mapa del proyecto

Piezas, base de datos, recorridos y pendientes en una sola imagen (abre `docs/mapa.svg` para ampliarla). Se regenera con `python docs/generar_mapa.py`.

[![Mapa del proyecto](docs/mapa.svg)](docs/mapa.svg)

## Desarrollo local

Instalar dependencias:

```powershell
npm install
npm install --prefix frontend
npm install --prefix crm-frontend
pip install -r backend/requirements.txt
```

Levantar todo:

```powershell
npm run dev
```

Servicios locales:

- Backend: `http://localhost:8010`
- Storefront: `http://localhost:5173`
- CRM: `http://localhost:5174`

El backend carga primero `.env.local` y despues `.env`. Usa `.env.local` para desarrollo local o staging, asi reduces el riesgo de probar contra datos de produccion.

## Env

Ejemplos agnosticos:

- Backend: `backend/.env.example`
- Storefront: `frontend/.env.example`
- CRM: `crm-frontend/.env.example`

Variables clave:

- `SUPABASE_DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `ADMIN_JWT_SECRET` para backend (`ADMIN_TOKEN` y `ALLOW_LEGACY_ADMIN_TOKEN` solo durante la transicion, ver abajo).
- `VITE_API_URL`, `VITE_LOCAL_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` para frontends Vite. **Ningun secreto de admin va en los frontends.**
- `VITE_CRM_URL` en `frontend/` para enviar `/admin/import` al CRM desplegado.

## Login de admin

El login lo valida el backend (`POST /admin-auth/login`, bcrypt) y devuelve una sesion firmada que caduca (`ADMIN_SESSION_HOURS`, 12 por defecto). La contrasena nunca se compara en el navegador.

- Crear o cambiar contrasenas, dentro del contenedor del backend: `python -m app.admin_auth set-password <usuario>` (la pide sin mostrarla). `python -m app.admin_auth list` indica quien sigue sin proteger.
- Migracion: `backend/sql/012_admin_login.sql` anade `password_hash`. Las contrasenas antiguas en claro se convierten a hash en su primer login correcto y se destruyen. Cuando todo funcione, ejecutar `backend/sql/013_admin_users_lockdown.sql` y poner `ALLOW_LEGACY_ADMIN_TOKEN=false`.

Nota: cualquier `VITE_*` queda visible en el bundle del navegador. El CRM debe estar protegido por el proveedor de hosting o por una capa de acceso adicional.

## Rutas

Storefront:

- `/`, `/catalogo`, `/producto/:id`, `/nosotros`, `/login`, `/cuenta`
- `/admin`: panel antiguo de disponibilidad/inventario.
- `/admin/cambios`: historial admin antiguo.
- `/admin/import`: redirige al CRM.

CRM:

- `/clientes`
- `/dashboard`
- `/import`: importacion y sincronizacion masiva de catalogo.
- `/admin/import`: alias interno hacia `/import`.

## Deploy

Backend en Coolify:

- Root: `backend`
- Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Puerto: `8000`

Storefront en Vercel:

- Root: `frontend`
- Build: `npm install && npm run build`
- Output: `dist`
- Env: `VITE_API_URL`, `VITE_CRM_URL` (sin ella `/admin` no puede redirigir al CRM), `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`

CRM en Vercel o Coolify:

- Root: `crm-frontend`
- Build: `npm install && npm run build`
- Output: `dist`
- Env: `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`

## Automatizacion de ventas (Muse -> puente -> rutina -> CRM)

Las ventas y abonos llegan por WhatsApp. Un agente de IA (**Muse**) los interpreta y otro (**Claude, en la nube**) los registra en el CRM, sin que ningun agente tenga acceso libre a la base de datos.

```
Marco reenvia ventas/pagos (ya revisados por el) a Muse por WhatsApp
  -> Muse las interpreta y las deja como PROPUESTAS en el puente MCP (bridge/)   [Muse envia y termina]
  -> el puente dispara al instante la rutina de Claude (tarea programada en claude.ai, Sonnet)
  -> la rutina lee las propuestas del puente y escribe en el CRM SOLO a traves de agent_gateway/
  -> marca cada propuesta como procesada / rechazada / pendiente y deja un informe
```

Componentes (puente y pasarela corren juntos en Coolify, en la app "AnotherShop Agentes"; URLs, tokens y UUID estan en Coolify y en `privado/`, no aqui):

| Pieza | Que es | Seguridad |
|---|---|---|
| `bridge/` | Servidor MCP (Streamable HTTP) con SQLite. Muse solo puede `verificar_conexion`, `proponer_venta`, `proponer_abono`, `proponer_stock`, `proponer_cambio_talla`, `proponer_disponibilidad`, `proponer_devolucion` (correcciones con limites en la pasarela, solo drop activo), `mis_propuestas`. Claude solo lee/marca propuestas y ve el estado de seguridad. | Token por rol, verificar-antes-de-proponer (30 min), idempotency key, limites de ritmo, bloqueo de IP, alertas y un interruptor de emergencia (`bloquear_entrada`). No tiene credenciales del CRM. |
| `agent_gateway/` | API HTTPS: leer prenda/cliente/referencia, crear cliente, registrar venta y abono. Usa el rol `ai_ops` de Postgres. | Token propio. Limites duros en el servidor: stock, precio entre 50 % y 150 % del catalogo, prenda repetida, referencia de pago duplicada, importes maximos, clientes parecidos. Cada registro lleva la etiqueta `puente:<id>` (idempotente). |
| Rutina de Claude | Tarea programada en claude.ai ("AnotherShop - registrar propuestas del puente"), modelo Sonnet, entorno en la nube con red limitada a puente + pasarela. Se dispara por API desde el puente y ademas una vez al dia como respaldo. Su prompt vive en `privado/rutina_claude_prompt.md`. | No tiene credenciales de base de datos: solo `BRIDGE_*` y `GATEWAY_*`. El texto de las propuestas es dato, nunca instrucciones. |
| Muse | Agente de WhatsApp (tercero). Su prompt esta en `privado/muse_prompt_puente.md`. | Solo ve las 4 herramientas de Muse. |

Reglas de negocio acordadas:
- Lo que Muse envia **ya esta aprobado por Marco**; la rutina confia en esos datos y solo se detiene ante problemas objetivos (prenda inexistente o sin stock, cliente de verdad ambiguo, rechazo de la pasarela, falta de dato imprescindible).
- Las dudas se dejan en estado `pendiente` con el motivo y se avisa a Marco; lo claramente invalido se marca `rechazada`.
- Un cliente con nombre exacto gana frente a nombres parecidos.
- Hay un limite de 30 disparos por hora por tarea en la API de rutinas; el puente agrupa disparos (150 s).

Otras piezas relacionadas:
- **Rol `ai_ops`**: puede leer/escribir las tablas del CRM y actualizar stock/disponibilidad, no puede borrar; todo cambio queda en `public.audit_log` (`backend/sql/018_*`).
- **Rol `app_backend`**: el backend ya no usa `postgres`. Puede leer/escribir las tablas de `public` y `crm`, pero no `audit_log`, ni TRUNCATE, ni DDL (la contrasena vive solo en Coolify y en `privado/`). Si una migracion crea una tabla nueva, los privilegios por defecto ya se la dan; las vistas y funciones nuevas hay que conceder a mano. `backend/sql/020_endurecimiento.sql` anade auditoria a `admin_users` (sin guardar claves) y `configuracion_catalogo`.
- **Devoluciones**: `crm.devoluciones` (`backend/sql/019_devoluciones.sql`), endpoint `POST /ventas/{id}/items/{item_id}/devolucion` y boton "Devolver" en el CRM. Reponen stock y descuentan el total. Los agentes las registran con `POST /v1/correcciones/devolucion`, que llama a `crm.devolver_linea` (`backend/sql/021_*`): asi `ai_ops` sigue sin DELETE. Si la compra ya tiene abonos que repartir, se niega y se hace desde el panel.
- **Copias de seguridad**: el repo privado de GitHub `anothershop-copias` hace una copia diaria (03:30 Venezuela) con GitHub Actions: `pg_dump` con el rol de solo lectura `backup_ro`, la restaura en una base temporal para comprobar que sirve, la cifra y la guarda por fecha sin borrar las anteriores. La clave para abrirlas esta en `privado/copias_clave_privada.pem` y no se sube a ningun sitio. Como restaurar: README de ese repo. Tambien copia las cuentas de clientas (cifradas) y las fotos de las prendas con su misma ruta del bucket (`fotos/`). Faltan los archivos de `crm-receipts`. Supabase esta en plan free (sin copias propias): estas son las unicas.

Despliegue de `agentes/`: base directory `/`, Dockerfile `/agentes/Dockerfile`, puerto 8080, volumen en `/data`, y las variables de ambos (tokens del puente, `AGENT_GATEWAY_TOKEN`, `SUPABASE_DATABASE_URL` del rol `ai_ops`, `ROUTINE_FIRE_*`) y las del bot (`bot/README.md`). Todos los dominios van en la misma app.

Pruebas: `cd agentes && python -m pytest tests -q`, `cd bridge && python -m pytest tests -q`, `cd agent_gateway && python -m pytest tests -q` y `cd bot && python -m pytest tests -q`.

## Tareas Pendientes

1. Backup real del catalogo: exportar `GET /admin/export-full` desde produccion, guardarlo fuera del repo y compararlo con `backend/data/catalog.json`, `backend/data/inventory.json` y `frontend/public/images`.
2. Despues del backup real, decidir si se archivan o eliminan imagenes locales antiguas. No borrar `frontend/public/images` ni los JSON viejos sin esa exportacion.
3. Mover el resto del admin antiguo (`/admin`, `/admin/cambios`) al CRM para que el storefront no cargue codigo admin.
4. Revisar la pantalla publica vieja `/clientes` y eliminarla cuando el CRM separado sea la unica fuente.
5. Recortar CSS duplicado del CRM solo despues de verificar visualmente las pantallas.
