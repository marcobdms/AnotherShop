/**
 * catalog.js — Capa de datos
 * Todos los fetch al backend van aquí.
 * Si cambias la URL del backend, solo tocas este archivo.
 */

import { clearAdminSession, getAdminToken, saveAdminSession } from '../utils/adminSession'

const API_URL = import.meta.env.VITE_API_URL || ''
const IS_LOCAL = typeof window !== 'undefined' && (
  window.location.hostname === 'localhost'
  || window.location.hostname === '127.0.0.1'
  || window.location.hostname.startsWith('192.168.')
  || window.location.hostname.startsWith('10.')
)
const API_ORIGIN = IS_LOCAL ? '' : API_URL

const BASE       = API_ORIGIN ? `${API_ORIGIN}/api`   : '/api'
const ADMIN_BASE = API_ORIGIN ? `${API_ORIGIN}/admin` : '/admin'
const CRM_BASE   = import.meta.env.VITE_API_URL ? `${import.meta.env.VITE_API_URL}/crm`   : '/crm'

// Login de admin: lo valida el backend y devuelve un token firmado con caducidad.
// En el bundle ya no viaja ningun secreto.
const ADMIN_AUTH_BASE = API_ORIGIN ? `${API_ORIGIN}/admin-auth` : '/admin-auth'

// ── Helpers internos ───────────────────────────────────────────────────────────

function adminHeaders() {
  const token = getAdminToken()
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

// 401 en /admin o /crm = sesion de admin caducada. Un 401 de checkout es de la
// cuenta de cliente y no debe cerrar la sesion de admin.
function isAdminResponse(res) {
  try {
    const { pathname } = new URL(res.url)
    return /^\/(admin|crm)(\/|$)/.test(pathname) || pathname === '/admin-auth/me'
  } catch (_) {
    return false
  }
}

async function handleResponse(res) {
  if (!res.ok) {
    if (res.status === 401 && isAdminResponse(res)) clearAdminSession({ expired: true })
    let detail = `Error ${res.status}`
    try {
      const body = await res.json()
      if (body.detail) detail = body.detail
    } catch (_) {}
    throw new Error(detail)
  }
  if (res.status === 204) return null
  return res.json()
}

// ── Endpoints públicos ─────────────────────────────────────────────────────────

export async function fetchCatalog() {
  const res = await fetch(`${BASE}/catalog`)
  if (!res.ok) throw new Error(`Error ${res.status}: no se pudo cargar el catálogo`)
  return res.json()
}

export async function fetchProducts() {
  const res = await fetch(`${BASE}/catalog`)
  if (!res.ok) throw new Error(`Error ${res.status}: no se pudieron cargar los productos`)
  const data = await res.json()
  return data.productos
}

export async function fetchProduct(id) {
  const res = await fetch(`${BASE}/products/${id}`)
  if (!res.ok) throw new Error(`Error ${res.status}: producto no encontrado`)
  return res.json()
}

export async function fetchMeta() {
  const res = await fetch(`${BASE}/meta`)
  if (!res.ok) throw new Error(`Error ${res.status}: no se pudo cargar la metadata`)
  return res.json()
}

export async function fetchFilters() {
  const res = await fetch(`${BASE}/filters`)
  if (!res.ok) throw new Error(`Error ${res.status}: no se pudieron cargar los filtros`)
  return res.json()
}

// ── Checkout ───────────────────────────────────────────────────────────────────
// Publico y sin token: el backend recalcula los precios y nada de esto mueve
// stock ni dinero hasta que el pedido se confirma en el CRM.

const CHECKOUT_BASE = `${BASE}/checkout`

export async function fetchPaymentMethods() {
  return handleResponse(await fetch(`${CHECKOUT_BASE}/metodos`))
}

export async function fetchRates() {
  return handleResponse(await fetch(`${CHECKOUT_BASE}/tasas`))
}

function bearer(token) {
  return token ? { Authorization: `Bearer ${token}` } : {}
}

// El dueño del pedido lo decide el servidor a partir de la sesion (token), no de
// un campo del cuerpo.
export async function createOrder(payload, token = '') {
  return handleResponse(await fetch(`${CHECKOUT_BASE}/pedidos`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...bearer(token) },
    body: JSON.stringify(payload),
  }))
}

export async function fetchMyOrders(token) {
  return handleResponse(await fetch(`${CHECKOUT_BASE}/mis-pedidos`, { headers: bearer(token) }))
}

export async function fetchOrder(numero) {
  return handleResponse(await fetch(`${CHECKOUT_BASE}/pedidos/${encodeURIComponent(numero)}`))
}

export async function declareOrderPayment(numero, payload) {
  return handleResponse(await fetch(`${CHECKOUT_BASE}/pedidos/${encodeURIComponent(numero)}/pago`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }))
}

export async function cancelOrder(numero) {
  return handleResponse(await fetch(`${CHECKOUT_BASE}/pedidos/${encodeURIComponent(numero)}/cancelar`, {
    method: 'POST',
  }))
}

export async function uploadOrderReceipt(numero, file, fields) {
  const form = new FormData()
  form.append('file', file)
  Object.entries(fields).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== '') form.append(key, value)
  })
  return handleResponse(await fetch(
    `${CHECKOUT_BASE}/pedidos/${encodeURIComponent(numero)}/comprobante`,
    { method: 'POST', body: form },
  ))
}

// ── Endpoints admin ────────────────────────────────────────────────────────────

/** Valida la contrasena en el backend y guarda la sesion. Devuelve el nombre de usuario. */
export async function loginAdmin(password) {
  const res = await fetch(`${ADMIN_AUTH_BASE}/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password }),
  })
  const data = await handleResponse(res)
  saveAdminSession({ token: data.token, usuario: data.usuario })
  return data.usuario
}

export async function adminFetchProducts() {
  const res = await fetch(`${ADMIN_BASE}/products`, {
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function adminFetchHistory() {
  const res = await fetch(`${ADMIN_BASE}/history`, {
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function adminPublishDraft(productos, nuevos_eventos_historial) {
  const res = await fetch(`${ADMIN_BASE}/publish`, {
    method: 'POST',
    headers: adminHeaders(),
    body: JSON.stringify({ productos, nuevos_eventos_historial }),
  })
  return handleResponse(res)
}

export async function adminFetchInventory(productId) {
  const res = await fetch(`${ADMIN_BASE}/inventory/${productId}`, {
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function adminSaveInventory(productId, variantes, usuario = 'admin') {
  const res = await fetch(`${ADMIN_BASE}/inventory/${productId}`, {
    method: 'PUT',
    headers: adminHeaders(),
    body: JSON.stringify({ variantes, usuario }),
  })
  return handleResponse(res)
}


// â”€â”€ CRM interno â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

export async function crmFetchClientes(q = '') {
  const params = q ? `?q=${encodeURIComponent(q)}` : ''
  const res = await fetch(`${CRM_BASE}/clientes${params}`, {
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function crmCreateCliente(cliente) {
  const res = await fetch(`${CRM_BASE}/clientes`, {
    method: 'POST',
    headers: adminHeaders(),
    body: JSON.stringify(cliente),
  })
  return handleResponse(res)
}

export async function crmUpdateCliente(clienteId, cliente) {
  const res = await fetch(`${CRM_BASE}/clientes/${clienteId}`, {
    method: 'PUT',
    headers: adminHeaders(),
    body: JSON.stringify(cliente),
  })
  return handleResponse(res)
}

export async function crmFetchCliente(clienteId) {
  const res = await fetch(`${CRM_BASE}/clientes/${clienteId}`, {
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function crmFetchCatalogo(q = '') {
  const params = q ? `?q=${encodeURIComponent(q)}` : ''
  const res = await fetch(`${CRM_BASE}/catalogo${params}`, {
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function crmFetchVentas(clienteId) {
  const res = await fetch(`${CRM_BASE}/clientes/${clienteId}/ventas`, {
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function crmCrearVenta(clienteId, venta) {
  const res = await fetch(`${CRM_BASE}/clientes/${clienteId}/ventas`, {
    method: 'POST',
    headers: adminHeaders(),
    body: JSON.stringify(venta),
  })
  return handleResponse(res)
}

export async function crmAnularVenta(ventaId, motivo = 'Correccion manual') {
  const res = await fetch(`${CRM_BASE}/ventas/${ventaId}`, {
    method: 'DELETE',
    headers: adminHeaders(),
    body: JSON.stringify({ motivo }),
  })
  return handleResponse(res)
}

export async function crmFetchAbonos(clienteId) {
  const res = await fetch(`${CRM_BASE}/clientes/${clienteId}/abonos`, {
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function crmCrearAbono(clienteId, abono) {
  const res = await fetch(`${CRM_BASE}/clientes/${clienteId}/abonos`, {
    method: 'POST',
    headers: adminHeaders(),
    body: JSON.stringify(abono),
  })
  return handleResponse(res)
}

export async function crmFetchComprobantes(clienteId) {
  const res = await fetch(`${CRM_BASE}/clientes/${clienteId}/comprobantes`, {
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function crmUploadComprobante(clienteId, file, usuario = 'admin') {
  const formData = new FormData()
  formData.append('file', file)

  const headers = adminHeaders()
  delete headers['Content-Type']

  const res = await fetch(
    `${CRM_BASE}/clientes/${clienteId}/comprobantes?usuario=${encodeURIComponent(usuario)}`,
    {
      method: 'POST',
      headers,
      body: formData,
    },
  )
  return handleResponse(res)
}

// ── Helpers ────────────────────────────────────────────────────────────────────

export function formatPrice(price) {
  return price.toLocaleString('en-US', {
    style: 'currency',
    currency: 'USD'
  })
}

export function buildWhatsAppLink(meta, producto, selectedSize = null) {
  const numero = meta.whatsapp.replace(/\D/g, '')
  const sizeText = selectedSize ? ` (Talla: ${selectedSize})` : ''
  const texto = encodeURIComponent(`${meta.whatsapp_mensaje}${producto.nombre}${sizeText} — Ref. ${producto.id}`)
  return `https://wa.me/${numero}?text=${texto}`
}

export function buildPayPalLink(meta, producto) {
  const nota = encodeURIComponent(`${producto.nombre} — Ref. ${producto.id}`)
  return `https://paypal.me/${meta.paypal}/${producto.precio}USD?note=${nota}`
}
