# Bot de clientas (WhatsApp)

Responde dudas de clientas en el numero de la tienda: prendas, tallas, precios (USD, EUR, USDT y
bolivares a tasa de la tienda, euro BCV o USDT), formas de pago y entregas. **No registra ventas ni pagos.**

```
clienta -> Meta (Cloud API) -> este servicio -> Claude Haiku
                                   |-> /api/catalog y /api/checkout/* de la tienda (solo lectura)
                                   '-> pasa a una persona lo que no deba contestar
```

No tiene credenciales de la base de datos ni del puente. Muse no participa: como mucho lee
`/admin/resumen`, que solo lleva cifras y nombres de prendas del catalogo.

## Probar sin WhatsApp

```
pip install -r requirements.txt
cp ficha.ejemplo.md ficha.md   # y rellenarla
TIENDA_API_URL=https://<backend> ANTHROPIC_API_KEY=... BOT_FICHA=ficha.md python simular.py
```

## Despliegue en Coolify

App nueva (aparte de "AnotherShop Agentes"): base directory `/bot`, Dockerfile, puerto 8080,
volumen en `/data` (registro de conversaciones y `ficha.md`), dominio con HTTPS.

| Variable | Para que |
|---|---|
| `TIENDA_API_URL` | Backend de la tienda, sin `/api` |
| `ANTHROPIC_API_KEY` | Clave de la consola de la API (se paga aparte de la suscripcion) |
| `WA_TOKEN`, `WA_PHONE_NUMBER_ID`, `WA_APP_SECRET` | App de Meta. Sin el secreto se rechaza todo |
| `WA_VERIFY_TOKEN` | Palabra que se repite al registrar el webhook (`https://<dominio>/wa/webhook`) |
| `WA_SOLO_NUMEROS` | Para pruebas: numeros permitidos, separados por comas |
| `WA_AVISAR_A` | Opcional: numero al que avisar, con un enlace para escribir a la clienta desde el movil (Meta exige que haya escrito al de la tienda en 24 h) |
| `BOT_ADMIN_TOKEN` | 24 caracteres o mas. Rutas `/admin/*` |
| `BOT_REPORT_TOKEN` | Opcional, 24 o mas. Solo `/admin/resumen` |
| `TASA_USDT_BS` | Opcional: fija la tasa USDT a mano |
| `BOT_LIBERAR_HORAS` | Por defecto 12: horas sin respuesta tras las que el bot vuelve a atender una conversacion pasada a una persona |
| `BOT_MODELO`, `BOT_ESFUERZO` | Por defecto `claude-haiku-5-5` y `medium` |

## Administracion (con `Authorization: Bearer <BOT_ADMIN_TOKEN>`)

- `GET /admin/pendientes`: quien espera a una persona.
- `GET /admin/conversacion?telefono=...`
- `POST /admin/responder` `{"telefono","texto"}`: contestar a mano (ventana de 24 h).
- `POST /admin/liberar` `{"telefono"}`: el bot vuelve a atender.
- `POST /admin/pausa` `{"activa": true}`: el bot deja de contestar.

## Que protege y que no

- El modelo no calcula dinero. Si una cifra de la respuesta no salio de la tienda, no se envia.
- Esa comprobacion **no detecta** el precio de otra prenda parecida ni una talla mal dicha.
- La tasa USDT es la mediana de anuncios P2P de Binance, una ruta no documentada que puede dejar
  de funcionar; entonces el bot pasa la conversacion (o se usa `TASA_USDT_BS`).
- Euros = dolares x tasa BCV dolar / tasa BCV euro.
- Una talla se ofrece solo si la prenda esta a la venta **y** tiene unidades apuntadas.

Pendiente: bandeja para contestar desde el movil, y probar con Meta, con el modelo real y con el catalogo real.

## Pruebas

```
python -m pytest tests -q
```
