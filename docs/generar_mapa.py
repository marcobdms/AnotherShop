"""Genera docs/mapa.svg (mapa completo del proyecto). Uso: python docs/generar_mapa.py
Para actualizarlo se cambian los textos de este archivo; no edites el SVG a mano.
Repositorio publico: aqui no van dominios internos, claves ni nombres de personas."""
from html import escape
from pathlib import Path

W = 2440
INK, GRIS, LINEA, SUAVE = "#0a0a0a", "#555555", "#cfcfcf", "#f6f6f6"
AZUL, VERDE, MORADO, NARANJA, ROJO = "#1d4ed8", "#15803d", "#7e22ce", "#b45309", "#b91c1c"
out: list[str] = []


def t(x, y, s, size=17, color=INK, weight=400, anchor="start"):
    out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(s)}</text>')


def rect(x, y, w, h, fill="#fff", stroke=INK, sw=1.6, r=8, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


def wrap(s, w, size):
    n, lines, cur = max(8, int(w / (size * 0.53))), [], ""
    for word in s.split():
        if len(cur) + len(word) + 1 > n and cur:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return lines + ([cur] if cur else [])


def box(x, y, w, h, title, body=(), color=INK, where="", dash="", size=16):
    """Caja con cabecera de color; body = lista de parrafos."""
    rect(x, y, w, h, "#fff", color, 2, 8, dash)
    t(x + 16, y + 29, title, 20, color, 700)
    yy = y + 29
    if where:
        yy += 21
        t(x + 16, yy, where, 14, GRIS)
    yy += 26
    for p in body:
        for ln in wrap(p, w - 30, size):
            t(x + 16, yy, ln, size)
            yy += size + 5
        yy += 3
    if yy - size > y + h:
        print(f"AVISO: se sale el texto de '{title}' ({yy - size:.0f} > {y + h})")


def arrow(pts, label="", color=INK, lx=None, ly=None, anchor="middle", dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    p = " ".join(f"{a},{b}" for a, b in pts)
    m = {INK: "k", AZUL: "b", VERDE: "g", MORADO: "m", NARANJA: "o"}[color]
    out.append(f'<polyline points="{p}" fill="none" stroke="{color}" stroke-width="2.4"{d} marker-end="url(#{m})"/>')
    if label:
        for i, ln in enumerate(label.split("|")):
            t(lx, ly + i * 18, ln, 14.5, color, 600, anchor)


def seccion(y, titulo, sub):
    out.append(f'<rect x="0" y="{y}" width="{W}" height="64" fill="{INK}"/>')
    t(60, y + 42, titulo, 28, "#fff", 700)
    t(W - 60, y + 41, sub, 18, "#dddddd", 400, "end")


# ---------------------------------------------------------------- cabecera
t(60, 72, "ANOTHER NPC SHOP: mapa del proyecto", 42, INK, 800)
t(60, 108, "Quién usa qué, dónde vive cada pieza, qué guarda la base de datos y qué está a medias. Actualizado: 31/12/2026.", 20, GRIS)
lx = 1560
for c, s in ((INK, "Pantallas"), (AZUL, "Servidor (Coolify)"), (VERDE, "Supabase"), (MORADO, "Agentes de IA"), (NARANJA, "A medias")):
    out.append(f'<rect x="{lx}" y="56" width="18" height="18" rx="4" fill="{c}"/>')
    t(lx + 26, 71, s, 17)
    lx += 60 + len(s) * 9

# ---------------------------------------------------------------- 1. piezas
seccion(140, "1. Las piezas y cómo se hablan", "Cada flecha dice para qué se usa esa conexión")
Y = 250
box(60, Y, 270, 150, "Clienta", ["Entra a la tienda desde el móvil o el PC. Puede comprar sin crear cuenta."])
box(60, Y + 330, 270, 150, "Marco", ["Entra al CRM con su contraseña: ventas, abonos, stock, pedidos."])

box(440, Y, 420, 270, "Tienda web", [
    "Inicio, catálogo, ficha, resumen, contacto, pago, seguimiento, login y cuenta.",
    "El carrito son los favoritos: talla y cantidad se guardan en el navegador de la clienta.",
    "Carpeta: frontend/"], where="Vercel. Se publica sola al subir a main")
box(440, Y + 300, 420, 270, "CRM", [
    "Dashboard, Clientes, Pedidos, Importar, Admin (stock y agotados), Instagram y Ajustes (métodos de pago y tasa).",
    "La sesión dura 12 h y se pierde al cerrar la pestaña.",
    "Carpeta: crm-frontend/"], where="Vercel. Se publica solo al subir a main")
box(440, Y + 600, 420, 110, "App de iPhone", ["Solo mira el catálogo. Sin publicar. Carpeta: ios/"], NARANJA, dash="8 6")

rect(1040, Y, 460, 710, "#f3f6ff", AZUL, 2)
t(1058, Y + 32, "Backend: el cerebro", 22, AZUL, 700)
t(1058, Y + 54, "Coolify (tu VPS). Python. Carpeta: backend/", 14.5, GRIS)
mods = [("Catálogo público", "Prendas y precios, sin coste ni datos privados"),
        ("Pedidos de la tienda", "Crea el pedido, recibe el pago y el comprobante"),
        ("Login de admin", "Comprueba la contraseña y da un pase de 12 h"),
        ("CRM", "Clientes, ventas, abonos, devoluciones, totales"),
        ("Catálogo admin", "Alta de prendas, stock, importar, subir fotos"),
        ("Instagram y reloj", "Cada minuto mira si toca publicar una prenda")]
for i, (a, b) in enumerate(mods):
    my = Y + 72 + i * 92
    rect(1058, my, 424, 78, "#fff", AZUL, 1.3, 6)
    t(1074, my + 30, a, 18, INK, 700)
    t(1074, my + 56, b, 15.5, GRIS)
t(1058, Y + 652, "Entra a la base con un usuario limitado:", 15)
t(1058, Y + 674, "no puede borrar tablas ni tocar el registro.", 15)

rect(1740, Y, 600, 530, "#f1faf4", VERDE, 2)
t(1758, Y + 32, "Supabase: donde se guarda todo", 22, VERDE, 700)
t(1758, Y + 54, "En la nube, plan gratis (no hace copias por su cuenta)", 14.5, GRIS)
box(1758, Y + 72, 564, 112, "Cuentas de clientas (Auth)", ["Email y contraseña de quien se registra en la tienda. No tiene nada que ver con el login del CRM."], VERDE)
box(1758, Y + 200, 564, 146, "Base de datos (Postgres)", ["Catálogo (esquema public): prendas, colores, tallas, stock.", "Negocio (esquema crm): clientes, ventas, abonos, pedidos. Detalle en la parte 2."], VERDE)
box(1758, Y + 362, 564, 152, "Archivos (Storage)", ["catalog-images: fotos de prendas. Público, cualquiera las ve.", "crm-receipts: comprobantes de pago. Privado, se abren con un enlace que caduca a los 7 días."], VERDE)

rect(1740, Y + 560, 600, 150, SUAVE, GRIS, 1.6)
t(1758, Y + 590, "Servicios de fuera", 20, INK, 700)
for i, (a, b) in enumerate((("Binance", "solo lee si llegó el pago"), ("Tasa BCV", "API propia y dos de respaldo"),
                            ("Gmail", "correos del pedido"), ("Instagram", "publica prendas"))):
    ex, ey = 1758 + (i % 2) * 290, Y + 622 + (i // 2) * 48
    t(ex, ey, a, 17, INK, 700)
    t(ex, ey + 20, b, 14.5, GRIS)

arrow([(330, Y + 75), (436, Y + 75)], "compra", INK, 383, Y + 64)
arrow([(330, Y + 405), (436, Y + 405)], "gestiona", INK, 383, Y + 394)
arrow([(860, Y + 111), (1054, Y + 111)], "ver prendas", INK, 950, Y + 101)
arrow([(860, Y + 203), (1054, Y + 203)], "pedir y pagar", INK, 950, Y + 193)
arrow([(860, Y + 325), (960, Y + 325), (960, Y + 295), (1054, Y + 295)], "entrar", INK, 1005, Y + 285)
arrow([(860, Y + 387), (1054, Y + 387)], "ventas y abonos", INK, 950, Y + 377)
arrow([(860, Y + 479), (1054, Y + 479)], "prendas y stock", INK, 950, Y + 469)
arrow([(860, Y + 545), (950, Y + 545), (950, Y + 571), (1054, Y + 571)], "publicar", INK, 1002, Y + 561)
arrow([(860, Y + 655), (1036, Y + 655)], "ver prendas", NARANJA, 948, Y + 645, dash="8 6")
arrow([(650, Y), (650, Y - 22), (2290, Y - 22), (2290, Y + 68)], "", VERDE)
t(1270, Y - 6, "La tienda habla directo con Supabase solo para: registrarse, iniciar sesión y guardar favoritos", 15.5, VERDE, 600, "middle")
arrow([(1500, Y + 128), (1754, Y + 128)], "¿quién es esta clienta?", AZUL, 1620, Y + 118)
arrow([(1500, Y + 273), (1754, Y + 273)], "lee y guarda datos", AZUL, 1620, Y + 263)
arrow([(1500, Y + 438), (1754, Y + 438)], "sube fotos|y comprobantes", AZUL, 1620, Y + 410)
arrow([(1500, Y + 635), (1736, Y + 635)], "consulta y avisa", AZUL, 1618, Y + 625)

# carril agentes
Z = 1040
rect(40, Z - 10, 1990, 412, "#fbf7ff", MORADO, 1.4, 10)
t(60, Z + 20, "Ventas que llegan por WhatsApp (automático)", 19, MORADO, 700)
box(60, Z + 40, 260, 220, "Marco en WhatsApp", ["Revisa la venta o el pago y se lo reenvía a Muse. Lo que manda ya está aprobado."])
box(430, Z + 40, 290, 220, "Muse", ["IA de Meta. Propone ventas, abonos y correcciones de stock, talla o devoluciones. Consulta stock y quién espera en el chat.", "No ve la base de datos."], MORADO, "WhatsApp")
box(830, Z + 40, 320, 220, "Puente", ["Buzón de propuestas. Tiene su propia base pequeña (SQLite).", "También contesta a Muse cuánto se vendió y quién debe."], AZUL, "Coolify, app Agentes. Carpeta: bridge/")
box(1260, Z + 40, 310, 220, "Rutina de Claude", ["Se despierta sola, lee cada propuesta, busca la prenda y la clienta y decide: registrar o dejar pendiente."], MORADO, "claude.ai (nube)")
box(1680, Z + 40, 330, 220, "Pasarela", ["Única puerta de la IA al CRM. Frena precios raros, ventas repetidas y referencias ya usadas. No puede borrar."], AZUL, "Coolify, app Agentes. agent_gateway/")
for a, b, s in ((320, 426, "reenvía"), (720, 826, "propone"), (1150, 1256, "despierta"), (1570, 1676, "registra")):
    arrow([(a, Z + 150), (b, Z + 150)], s, MORADO, (a + b) / 2, Z + 139)
box(2080, Z + 40, 260, 220, "Copias", ["Copia diaria de datos, cuentas (cifradas) y fotos en un repo privado de GitHub."], AZUL, "GitHub: anothershop-copias")
arrow([(1845, Z + 40), (1845, Z - 30), (2372, Z - 30), (2372, Y + 255), (2326, Y + 255)], "", AZUL)
t(1860, Z - 38, "guarda la venta o el abono", 14.5, AZUL, 600)
arrow([(2340, Z + 150), (2404, Z + 150), (2404, Y + 300), (2326, Y + 300)], "", AZUL)
t(2396, Z + 60, "lee", 14.5, AZUL, 600, "end")

box(60, Z + 286, 1950, 100, "Bot de clientas (conectado a Meta; falta una clave que no caduque)", [
    "Contesta dudas y manda fotos en el número de la tienda con Gemini: lee precios y stock, no registra nada. Lo delicado se lo pasa a Marco, que responde desde /panel o desde WhatsApp Business."],
    NARANJA, "Coolify, app Agentes. Carpeta: bot/", "8 6")

# ---------------------------------------------------------------- 2. base de datos
B = 1490
seccion(B, "2. La base de datos por dentro", "Flecha = \"uno tiene varios\". Línea de puntos = copia el dato, no lo enlaza")
CW, CH = 320, 176
X = [60, 440, 820, 1200, 1580, 1960]


def tabla(col, y, nombre, desc, campos, color=VERDE):
    x = X[col]
    rect(x, y, CW, CH, "#fff", color, 1.8, 6)
    out.append(f'<path d="M{x} {y+38} V{y+6} a6 6 0 0 1 6 -6 H{x+CW-6} a6 6 0 0 1 6 6 V{y+38} Z" fill="{color}"/>')
    t(x + 14, y + 26, nombre, 18, "#fff", 700)
    yy = y + 62
    for ln in wrap(desc, CW - 28, 16):
        t(x + 14, yy, ln, 16)
        yy += 21
    yy += 5
    for ln in wrap(campos, CW - 28, 14.5):
        t(x + 14, yy, ln, 14.5, GRIS)
        yy += 19
    if yy - 14 > y + CH:
        print(f"AVISO: tabla '{nombre}' se sale")


r1, r2, r3, r4 = B + 122, B + 400, B + 646, B + 900
CRM, SIS = "#0f766e", "#525252"
t(60, r1 - 18, "Catálogo", 20, VERDE, 700)
t(1200, r1 - 18, "Cuentas y ajustes de la tienda", 20, VERDE, 700)
tabla(0, r1, "productos", "Cada prenda.", "nombre, ref, marca, precio, precio de coste, foto principal, drop, disponible (sí/no)")
tabla(1, r1, "variantes", "Los colores de cada prenda.", "color, foto del color")
tabla(2, r1, "inventario", "Cuántas quedan de cada talla.", "talla, stock, disponible")
tabla(3, r1, "auth.users", "Clientas registradas en la tienda. La maneja Supabase.", "email, contraseña cifrada")
tabla(4, r1, "favorites", "Favoritos de cada clienta con cuenta (son su carrito).", "clienta, prenda")
tabla(5, r1, "configuracion_catalogo", "Los Ajustes de la tienda, en una sola fila.", "WhatsApp, métodos de pago, tasa manual, filtros")
ym = r1 + 96
arrow([(X[0] + CW, ym), (X[1] - 4, ym)], "", VERDE)
arrow([(X[1] + CW, ym), (X[2] - 4, ym)], "", VERDE)
arrow([(X[3] + CW, ym), (X[4] - 4, ym)], "", VERDE)

t(60, r2 - 44, "Pedidos web", 20, CRM, 700)
t(820, r2 - 44, "Negocio (CRM)", 20, CRM, 700)
tabla(0, r2, "pedido_items", "Prendas de cada pedido, con el precio de ese momento.", "prenda, color, talla, cantidad, precio", CRM)
tabla(1, r2, "pedidos", "Lo que pide una clienta en la web. Aún no es una venta.", "número ANPC-XXXXXX, estado, nombre, teléfono, total", CRM)
tabla(2, r2, "clientes", "Las clientas del CRM.", "nombre, teléfono, email, notas. Puede enlazar con su cuenta de la tienda", CRM)
tabla(3, r2, "ventas", "Cada compra. Es lo que cuenta en los totales.", "total, drop, activa o anulada, nota", CRM)
tabla(4, r2, "venta_items", "Prendas de cada venta.", "prenda, color, talla, cantidad, precio cobrado", CRM)
tabla(5, r2, "devoluciones", "Prendas devueltas. Vuelven al stock y bajan el total.", "prenda, importe, motivo", CRM)
tabla(0, r3, "pedido_pagos", "Pago que la clienta dice haber hecho.", "método, moneda, tasa, referencia, comprobante, verificado", CRM)
tabla(1, r3, "pedido_emails", "Qué correos se enviaron.", "recibido, verificado, confirmado, cancelado", CRM)
tabla(2, r3, "comprobantes_cliente", "Fotos de pagos subidas desde el CRM.", "enlace al archivo privado", CRM)
tabla(3, r3, "abonos", "Cada pago que hace una clienta.", "monto, moneda, tasa, valor en USD, método, drop", CRM)
tabla(4, r3, "abono_asignaciones", "Reparte cada abono entre las compras que debe.", "abono, venta, monto", CRM)
rect(X[5], r3, CW, CH, "#eefaf8", CRM, 1.8, 6, "6 5")
t(X[5] + 14, r3 + 30, "¿Cuánto debe una clienta?", 18, CRM, 700)
for i, ln in enumerate(("Suma de sus ventas activas", "menos la suma de sus abonos,", "solo del drop activo.", "No se guarda: se calcula", "cada vez.")):
    t(X[5] + 14, r3 + 62 + i * 22, ln, 16)
yq = r2 + 96


def rel(pts, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    out.append(f'<polyline points="{" ".join(f"{a},{b}" for a, b in pts)}" fill="none" stroke="{CRM}" stroke-width="2.4"{d} marker-end="url(#c)"/>')


rel([(X[1], yq), (X[0] + CW + 4, yq)])
rel([(X[2] + CW, yq), (X[3] - 4, yq)])
rel([(X[3] + CW, yq), (X[4] - 4, yq)])
rel([(X[1] + CW, yq), (X[2] - 4, yq)])
t((X[1] + CW + X[2]) / 2, yq - 26, "al con-", 13.5, CRM, 600, "middle")
t((X[1] + CW + X[2]) / 2, yq - 10, "firmar", 13.5, CRM, 600, "middle")
rel([(640, r2), (640, r2 - 22), (1270, r2 - 22), (1270, r2 - 4)])
t(1110, r2 - 28, "al confirmarlo crea la venta", 14.5, CRM, 600, "middle")
rel([(1440, r2), (1440, r2 - 22), (2120, r2 - 22), (2120, r2 - 4)])
mid = r2 + CH + 34
rel([(520, r2 + CH), (520, mid), (220, mid), (220, r3 - 4)])
rel([(640, r2 + CH), (640, r3 - 4)])
rel([(900, r2 + CH), (900, r3 - 4)])
rel([(1060, r2 + CH), (1060, mid), (1300, mid), (1300, r3 - 4)])
rel([(1440, r2 + CH), (1440, mid), (1740, mid), (1740, r3 - 4)])
rel([(X[3] + CW, r3 + 96), (X[4] - 4, r3 + 96)])
# copia desde productos
rel([(340, r1 + CH), (340, r2 - 4)], "3 6")
rel([(360, r1 + CH), (360, r1 + CH + 26), (1830, r1 + CH + 26), (1830, r2 - 4)], "3 6")
t(380, r1 + CH + 20, "la venta y el pedido copian nombre, foto y precio: si cambias la prenda, el historial no cambia", 14.5, CRM, 600)

t(60, r4 - 18, "Sistema", 20, SIS, 700)
tabla(0, r4, "admin_users", "Quién puede entrar al CRM.", "usuario, contraseña cifrada (nadie puede leerla)", SIS)
tabla(1, r4, "audit_log", "La caja negra: quién cambió qué y cuándo. Se llena sola.", "tabla, antes, después", SIS)
tabla(2, r4, "historial_catalogo", "Cambios de agotado y disponible hechos desde Admin.", "prenda, usuario, fecha", SIS)
tabla(3, r4, "instagram_posts y _log", "Qué prendas ya se publicaron y cada intento.", "enlace, resultado", SIS)
tabla(4, r4, "instagram_cron y _runs", "A qué horas publica solo y cada disparo.", "activo, horarios, cantidad", SIS)
tabla(5, r4, "instagram_token", "Guarda la llave de Instagram cuando se renueva. Hoy vacía.", "llave, caducidad", SIS)

# ---------------------------------------------------------------- 3. recorridos
F = r4 + CH + 50
seccion(F, "3. Qué pasa, paso a paso", "Seis recorridos completos")
flujos = [
    ("Compra en la web", INK, ["Clienta elige talla y da sus datos", "Se crea el pedido. No aparta la prenda", "Paga y declara el pago, con foto si quiere", "Si es Binance, se comprueba solo", "Marco lo confirma en CRM > Pedidos", "Nace la venta, baja el stock y sale el correo"]),
    ("Venta por WhatsApp", MORADO, ["Marco reenvía el mensaje a Muse", "Muse deja la propuesta en el puente", "El puente despierta a la rutina de Claude", "La pasarela revisa precio, stock y repetidos", "Se guarda la venta o el abono en el CRM", "Si algo no cuadra queda pendiente y avisa"]),
    ("Marco entra al CRM", AZUL, ["Escribe la contraseña", "El backend la compara con admin_users", "Tras 8 fallos bloquea 10 minutos", "Devuelve un pase firmado de 12 h", "El navegador lo enseña en cada petición", "Caduca o cierras la pestaña: otra vez"]),
    ("Cuenta de clienta", VERDE, ["Se registra con email y contraseña", "Supabase guarda la cuenta", "Sus favoritos pasan del navegador a la cuenta", "Al comprar, el pedido queda a su nombre", "En Mi cuenta ve sus pedidos", "Sin cuenta: consulta con el número de pedido"]),
    ("Foto de una prenda", VERDE, ["Se sube en CRM > Importar", "El backend la manda a catalog-images", "En productos solo se guarda el enlace", "La tienda la enseña desde Supabase", "Para Instagram se recorta a 4:5", "El comprobante va aparte, en privado"]),
    ("Trabajar en tu PC", GRIS, ["npm run dev arranca las tres partes", "Backend 8010, tienda 5173, CRM 5174", "En tu PC no hay base de datos propia", "Usa la que diga el archivo .env", "Hoy es la real: lo que toques es real", "Subir a main publica tienda y CRM"]),
]
fy = F + 92
for nombre, c, pasos in flujos:
    t(60, fy + 40, nombre, 20, c, 700)
    for i, p in enumerate(pasos):
        x = 320 + i * 346
        rect(x, fy, 306, 76, "#fff", c, 1.8, 8)
        for j, ln in enumerate(wrap(p, 280, 16.5)):
            t(x + 14, fy + 32 + j * 23, ln, 16.5)
        if i < 5:
            out.append(f'<path d="M{x+308} {fy+38} h28 m-9 -7 l9 7 l-9 7" fill="none" stroke="{c}" stroke-width="2.4"/>')
    fy += 104

# ---------------------------------------------------------------- 4. pendientes
P = fy + 24
seccion(P, "4. Lo que está a medias o falta", "De más a menos importante en cada columna")
cols = [
    ("Falta", ROJO, [
        ("Copiar comprobantes", "La copia diaria trae datos, fotos y cuentas, pero no los archivos de comprobantes."),
        ("Recuperar contraseña", "La clienta que olvida su contraseña no puede cambiarla. Está el correo diseñado, falta la pantalla."),
        ("Apartar la prenda", "Dos clientas pueden pedir la misma prenda única. Se la lleva la primera que confirmes."),
    ]),
    ("A medias", NARANJA, [
        ("Clave de WhatsApp", "La clave temporal caducó el 30/12 y el bot no contesta. Falta una permanente y redesplegar Agentes."),
        ("Drop 3", "Se carga oculto en la tienda. Faltan precios y lanzarlo. El drop activo sigue siendo el 2."),
        ("Agotado se marca a mano", "Al vender baja el stock, pero la tienda sigue mostrando la prenda hasta marcarla en Admin. Al anular, igual."),
        ("Pago por la web", "Funciona, pero todavía no ha pasado ningún pedido real pagado de principio a fin."),
        ("Fotos por WhatsApp", "Muse pasa el texto del comprobante, no la imagen. La foto hay que subirla en el CRM."),
        ("App de iPhone", "Enseña el catálogo pero no crea pedidos, y pone los precios en euros en vez de dólares."),
    ]),
    ("Por limpiar o decidir", SIS, [
        ("Pantalla /clientes de la tienda", "Es el CRM viejo, repetido dentro de la tienda. Pide contraseña, pero sobra."),
        ("Fotos y listas antiguas", "157 imágenes en frontend/public/images y dos JSON en backend/data. Ya mandan Supabase y la base."),
        ("Ajustes sin uso en Coolify", "ADMIN_TOKEN, GROQ_API_KEY y CORS_ORIGINS: el código ya no los usa."),
        ("Zelle y transferencia", "Existen en Ajustes, pero están apagados. Activos: Binance, efectivo, pago móvil y PayPal."),
        ("Diseño repetido", "El CRM y la tienda comparten estilos copiados. No molesta, solo ocupa."),
    ]),
]
fin = P
for k, (nombre, c, items) in enumerate(cols):
    x, y, w = 60 + k * 780, P + 104, 740
    t(x, y, nombre, 24, c, 800)
    y += 18
    for a, b in items:
        lines = wrap(b, w - 40, 17)
        h = 48 + len(lines) * 23
        rect(x, y, w, h, "#fff", c, 1.8, 8, "8 6" if c == NARANJA else "")
        t(x + 18, y + 30, a, 19, INK, 700)
        for j, ln in enumerate(lines):
            t(x + 18, y + 56 + j * 23, ln, 17, "#333333")
        y += h + 14
    fin = max(fin, y)
H = fin + 40

marks = "".join(f'<marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>'
                for i, c in (("k", INK), ("b", AZUL), ("g", VERDE), ("m", MORADO), ("o", NARANJA), ("c", CRM)))
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Inter, \'Segoe UI\', Arial, sans-serif" role="img" '
       f'aria-label="Mapa del proyecto Another NPC Shop: piezas, base de datos, recorridos y pendientes"><defs>{marks}</defs>'
       f'<rect width="{W}" height="{H}" fill="#fff"/>' + "\n".join(out) + "</svg>\n")
Path(__file__).with_name("mapa.svg").write_text(svg, encoding="utf-8")
print("ok", W, H)
