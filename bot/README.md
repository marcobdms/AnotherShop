# Bot de clientas (WhatsApp)

Responde dudas de clientas en el numero de la tienda: prendas, tallas, precios (USD, EUR, USDT y
bolivares a tasa de la tienda, euro BCV o USDT), formas de pago y entregas. **No registra ventas ni pagos.**

```
clienta -> Meta (Cloud API) -> este servicio -> Gemini (o Claude)
                                   |-> /api/catalog y /api/checkout/* de la tienda (solo lectura)
                                   '-> pasa a una persona lo que no deba contestar
```

No tiene credenciales de la base de datos ni del puente. Muse no participa: como mucho lee
`/admin/resumen`, que solo lleva cifras y nombres de prendas del catalogo.

## Probar sin WhatsApp

```
pip install -r requirements.txt
cp ficha.ejemplo.md ficha.md   # y rellenarla
TIENDA_API_URL=https://<backend> GEMINI_API_KEY=... BOT_FICHA=ficha.md python simular.py
```

## Despliegue en Coolify

Va dentro de la app "AnotherShop Agentes" (ver `agentes/`): se publica al desplegarla. Usa su volumen
`/data` para el registro de conversaciones (`bot.db`) y la ficha (`ficha.md`, como archivo en Coolify,
porque no esta en el repositorio). Si el bot no arranca, el puente y la pasarela siguen funcionando.

| Variable | Para que |
|---|---|
| `TIENDA_API_URL` | Backend de la tienda, sin `/api` |
| `GEMINI_API_KEY` | Clave de Google AI Studio. Si esta puesta, se usa Gemini |
| `ANTHROPIC_API_KEY` | Alternativa: clave de la consola de Claude (se paga aparte de la suscripcion) |
| `WA_TOKEN`, `WA_PHONE_NUMBER_ID`, `WA_APP_SECRET` | App de Meta. Sin el secreto se rechaza todo |
| `WA_VERIFY_TOKEN` | Palabra que se repite al registrar el webhook (`https://<dominio>/wa/webhook`) |
| `WA_SOLO_NUMEROS` | Para pruebas: numeros permitidos, separados por comas |
| `WA_AVISAR_A` | Opcional: numero al que avisar, con un enlace para escribir a la clienta desde el movil (Meta exige que haya escrito al de la tienda en 24 h) |
| `BOT_ADMIN_TOKEN` | 24 caracteres o mas. Rutas `/admin/*` |
| `BOT_REPORT_TOKEN` | Opcional, 24 o mas. Solo `/admin/resumen` |
| `TASA_USDT_BS` | Opcional: fija la tasa USDT a mano |
| `BOT_LIBERAR_HORAS` | Por defecto 12: horas sin respuesta tras las que el bot vuelve a atender una conversacion pasada a una persona |
| `BOT_ESPERA_SEGUNDOS` | Por defecto 4: se espera a que la clienta deje de escribir y se contesta todo junto |
| `BOT_MODELO` | Con Gemini: `gemini-3.5-flash-lite` (si falla, `gemini-3.1-flash-lite`). Con Claude: `claude-haiku-5-5` |
| `BOT_ESFUERZO` | Solo Claude. Por defecto `medium` |

## Fotos

Si la clienta pide fotos, manda hasta 3 con nombre, precio y talla en el pie (la primera foto de cada
prenda). Se convierten a JPEG al enviarlas porque WhatsApp no admite AVIF ni WebP.

## Catalogo para Meta

`https://<dominio>/wa/catalogo.csv` es la lista que lee Commerce Manager (origen de datos programado):
las prendas a la venta con stock, precio en USD y foto JPEG cuadrada (`/wa/foto/<id>.jpg`). Es
publica, como la web. `TIENDA_WEB_URL` cambia el enlace a la tienda (por defecto el de Vercel).

## Contestar desde el movil

`https://<dominio>/panel`: pide una vez la clave `BOT_ADMIN_TOKEN` y muestra los chats, las fotos y
comprobantes que mandan las clientas, responder a mano, devolver un chat al bot y pausarlo. En el movil
se puede "Anadir a pantalla de inicio". No avisa con notificaciones; los archivos caducan a los 7 dias.

## Numero compartido con la app de WhatsApp Business

El numero de la tienda sigue en la app del movil (coexistencia). En Meta, en el webhook, hay que
suscribir `messages` **y** `smb_message_echoes`: con el segundo el bot se entera de lo que se contesta
desde la app y calla en ese chat (`BOT_LIBERAR_HORAS`). Los mensajes automaticos de bienvenida o
ausencia de la app conviene desactivarlos. No hace falta llamar a `/register`.

## Administracion (con `Authorization: Bearer <BOT_ADMIN_TOKEN>`)

- `GET /admin/conversaciones`: todos los chats y si el bot esta en pausa.
- `GET /admin/archivo?id=...`: un archivo recibido.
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

Pendiente: probar con Meta. Meta avisa de que en clientas con nombre de usuario el telefono puede no
llegar; hoy esos mensajes se ignoran.

## Pruebas

```
python -m pytest tests -q
```
