# Encargo para el agente de casa

> Obsoleto (30/12/2026): el bot ya esta en `main` y va dentro de la app "AnotherShop Agentes". Ver `README.md`.

El bot de clientas **ya esta programado** en esta carpeta. No lo reescribas: pruebalo y despliegalo.
Lee antes `README.md` (el de esta carpeta) y el `CLAUDE.md` del repositorio.

Trabaja en un worktree aparte para no tocar los cambios sin guardar de la copia principal:

    git fetch origin
    git worktree add ../AnotherShop-bot claude/moved-session-j6l447

## Pasos

1. Con Marco, copiar `ficha.ejemplo.md` a `ficha.md` y rellenarla. No la subas al repositorio.
2. Probar con `simular.py` contra el backend real (el que ya corre en Coolify).
3. Comprobar contra la web: precios, tallas con stock y tasas. La tasa USDT sale de una ruta
   no oficial de Binance que no se ha probado nunca; si falla, fijar `TASA_USDT_BS`.
4. Crear en Coolify una app **nueva**: base directory `/bot`, rama `claude/moved-session-j6l447`,
   volumen en `/data`. No tocar las apps del backend ni de Agentes.
5. Meta: app, numero nuevo y webhook. Empezar con `WA_SOLO_NUMEROS`.

## Decidido por Marco

- Bot aparte para clientas, solo catalogo y stock. No gestiona ventas ni pagos.
- Muse sigue con las ventas como hasta ahora; como mucho lee `/admin/resumen`.
- Dar la tasa que pida la clienta (tienda, euro BCV o USDT).

## Sin probar o sin hacer

- Nunca ha hablado con el backend real, con la API de Claude ni con Meta.
- No hay bandeja para contestar desde el movil (opciones: Chatwoot o una pantalla en el CRM).
- No fusionar a `main` sin permiso de Marco (despliega la web).
