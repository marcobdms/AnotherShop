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
const CRM_BASE   = API_ORIGIN ? `${API_ORIGIN}/crm`   : '/crm'
const INSTAGRAM_BASE = API_ORIGIN ? `${API_ORIGIN}/instagram` : '/instagram'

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
    return /^\/(admin|crm|instagram)(\/|$)/.test(pathname) || pathname === '/admin-auth/me'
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

export async function adminUpdateProduct(productId, producto) {
  const res = await fetch(`${ADMIN_BASE}/products/${productId}`, {
    method: 'PUT',
    headers: adminHeaders(),
    body: JSON.stringify(producto),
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


export async function adminExportFull() {
  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), 15000)
  try {
    const res = await fetch(`${ADMIN_BASE}/export-full`, {
      headers: adminHeaders(),
      signal: controller.signal,
    })
    return await handleResponse(res)
  } catch (error) {
    if (error.name === 'AbortError') {
      throw new Error('El catálogo tardó demasiado en responder. Recarga o comprueba el backend.')
    }
    throw error
  } finally {
    window.clearTimeout(timeout)
  }
}

export async function adminSyncAll(productos, usuario = 'admin', version = '') {
  const res = await fetch(`${ADMIN_BASE}/sync-all`, {
    method: 'PUT',
    headers: adminHeaders(),
    body: JSON.stringify({ productos, usuario, version }),
  })
  return handleResponse(res)
}

export async function adminUploadImage(file) {
  const formData = new FormData()
  formData.append('file', file)
  
  // Need to get headers but exclude Content-Type so the browser sets the boundary correctly
  const headers = adminHeaders()
  delete headers['Content-Type']

  const res = await fetch(`${ADMIN_BASE}/upload-image`, {
    method: 'POST',
    headers,
    body: formData,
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

export async function crmDeleteCliente(clienteId) {
  const res = await fetch(`${CRM_BASE}/clientes/${clienteId}`, {
    method: 'DELETE',
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function crmDeleteClientes(clienteIds) {
  const res = await fetch(`${CRM_BASE}/clientes`, {
    method: 'DELETE',
    headers: adminHeaders(),
    body: JSON.stringify({ ids: clienteIds }),
  })
  return handleResponse(res)
}

export async function crmImportarHistorico(datos, usuario = 'admin') {
  const res = await fetch(`${CRM_BASE}/importar-json`, {
    method: 'POST',
    headers: adminHeaders(),
    body: JSON.stringify({ datos, usuario }),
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

export async function crmEditarVenta(ventaId, venta) {
  const res = await fetch(`${CRM_BASE}/ventas/${ventaId}`, {
    method: 'PUT',
    headers: adminHeaders(),
    body: JSON.stringify(venta),
  })
  return handleResponse(res)
}

export async function crmDevolverPrenda(ventaId, itemId, motivo = 'Devolucion del cliente') {
  const res = await fetch(`${CRM_BASE}/ventas/${ventaId}/items/${itemId}/devolucion`, {
    method: 'POST',
    headers: adminHeaders(),
    body: JSON.stringify({ motivo }),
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

// Tasas BCV del dia (publica): para convertir abonos en Bs/EUR a USD.
export async function crmFetchTasas() {
  const res = await fetch(`${BASE}/checkout/tasas`)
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

// ── Pedidos de la tienda publica ───────────────────────────────────────────────

export async function crmFetchDrops() {
  const res = await fetch(`${CRM_BASE}/drops`, { headers: adminHeaders() })
  return handleResponse(res)
}

export async function crmFetchHistorialDrop(clienteId, drop) {
  const res = await fetch(
    `${CRM_BASE}/clientes/${clienteId}/historial?drop=${encodeURIComponent(drop)}`,
    { headers: adminHeaders() },
  )
  return handleResponse(res)
}

export async function crmFetchPedidos({ estado = '', q = '' } = {}) {
  const params = new URLSearchParams()
  if (estado) params.set('estado', estado)
  if (q) params.set('q', q)
  const res = await fetch(`${CRM_BASE}/pedidos?${params}`, { headers: adminHeaders() })
  return handleResponse(res)
}

export async function crmConfirmarPedido(
  pedidoId,
  { usuario = 'admin', registrarPago = true, cobroEfectivo = false } = {},
) {
  const res = await fetch(`${CRM_BASE}/pedidos/${pedidoId}/confirmar`, {
    method: 'POST',
    headers: adminHeaders(),
    body: JSON.stringify({
      usuario,
      registrar_pago: registrarPago,
      cobro_efectivo: cobroEfectivo,
    }),
  })
  return handleResponse(res)
}

export async function crmCambiarEstadoPedido(pedidoId, estado, motivo = '') {
  const res = await fetch(`${CRM_BASE}/pedidos/${pedidoId}/estado`, {
    method: 'POST',
    headers: adminHeaders(),
    body: JSON.stringify({ estado, motivo }),
  })
  return handleResponse(res)
}

export async function crmBinanceEstado() {
  const res = await fetch(`${CRM_BASE}/conciliacion/binance/estado`, { headers: adminHeaders() })
  return handleResponse(res)
}

export async function crmConciliarBinance() {
  const res = await fetch(`${CRM_BASE}/conciliacion/binance`, {
    method: 'POST',
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

export async function crmRechazarPagoPedido(pagoId, usuario = 'admin') {
  const res = await fetch(
    `${CRM_BASE}/pedidos/pagos/${pagoId}/rechazar?usuario=${encodeURIComponent(usuario)}`,
    { method: 'POST', headers: adminHeaders() },
  )
  return handleResponse(res)
}

// ── Ajustes de la tienda (meta) ────────────────────────────────────────────────

export async function adminFetchMeta() {
  const res = await fetch(`${ADMIN_BASE}/meta`, { headers: adminHeaders() })
  return handleResponse(res)
}

export async function adminUpdateMeta(meta) {
  const res = await fetch(`${ADMIN_BASE}/meta`, {
    method: 'PUT',
    headers: adminHeaders(),
    body: JSON.stringify(meta),
  })
  return handleResponse(res)
}

// ── Helpers ────────────────────────────────────────────────────────────────────

export async function crmFetchDashboard({ desde, hasta, timezone = 'Europe/Madrid' }) {
  const params = new URLSearchParams({ desde, hasta, timezone })
  const res = await fetch(`${CRM_BASE}/dashboard/resumen?${params.toString()}`, {
    headers: adminHeaders(),
  })
  return handleResponse(res)
}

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

// ── Instagram ─────────────────────────────────────────────────────────────────

export async function instagramStatus() {
  const res = await fetch(`${INSTAGRAM_BASE}/status`, { headers: adminHeaders() })
  return handleResponse(res)
}

export async function instagramDrafts() {
  const res = await fetch(`${INSTAGRAM_BASE}/drafts`, { headers: adminHeaders() })
  return handleResponse(res)
}

export async function instagramHistory(limit = 100) {
  const res = await fetch(`${INSTAGRAM_BASE}/history?limit=${limit}`, { headers: adminHeaders() })
  return handleResponse(res)
}

export async function instagramPublish(productoId, usuario = 'admin') {
  const res = await fetch(`${INSTAGRAM_BASE}/publish`, {
    method: 'POST',
    headers: adminHeaders(),
    body: JSON.stringify({ producto_id: productoId, dry_run: false, usuario }),
  })
  return handleResponse(res)
}

export async function instagramPublishBatch(cantidad, usuario = 'admin') {
  const res = await fetch(`${INSTAGRAM_BASE}/publish-batch`, {
    method: 'POST',
    headers: adminHeaders(),
    body: JSON.stringify({ cantidad, dry_run: false, usuario }),
  })
  return handleResponse(res)
}

export async function instagramCronGet() {
  const res = await fetch(`${INSTAGRAM_BASE}/cron`, { headers: adminHeaders() })
  return handleResponse(res)
}

export async function instagramCronUpdate({ activo, cantidad, horarios, pruebaEn }) {
  const res = await fetch(`${INSTAGRAM_BASE}/cron`, {
    method: 'PUT',
    headers: adminHeaders(),
    body: JSON.stringify({ activo, cantidad, horarios, prueba_en: pruebaEn || null }),
  })
  return handleResponse(res)
}

export async function instagramCronRuns(limit = 50) {
  const res = await fetch(`${INSTAGRAM_BASE}/cron/runs?limit=${limit}`, { headers: adminHeaders() })
  return handleResponse(res)
}
