/**
 * Admin.jsx — Panel de administración
 * Ruta: /admin
 * Auth: contraseña validada contra tabla 'admin_users' de Supabase
 */

import { useState, useEffect, useCallback } from 'react'
import { Link } from 'react-router-dom'
import { adminFetchProducts, adminFetchHistory, adminPublishDraft, adminFetchInventory, adminUpdateProduct, formatPrice } from '../api/catalog'
import InventoryModal from './InventoryModal'

const TALLAS_GLOBALES = ['XS', 'S', 'M', 'L', 'XL']

// ── Estilos específicos de Admin ────────────────────────────────────────────────
const css = `
  /* ── Cinta de Admin ───────────────────────────────────────────────────────── */
  .adm-banner {
    width: 100%;
    overflow: hidden;
    background: #111;
    color: #f0c040;
    border-bottom: 1px solid #333;
    white-space: nowrap;
    height: 36px;
    display: flex;
    align-items: center;
    font-family: var(--font);
    font-size: 0.7rem;
    letter-spacing: 0.18em;
  }
  .adm-banner-track {
    display: flex;
    width: max-content;
    animation: admBannerScroll 18s linear infinite;
  }
  .adm-banner-track span {
    padding-right: 80px;
  }
  @keyframes admBannerScroll {
    from { transform: translateX(0); }
    to   { transform: translateX(-50%); }
  }

  .adm-header {
    position: sticky;
    top: 0;
    z-index: 100;
    background: var(--white);
    border-bottom: 1px solid var(--grey-200);
    padding: 1.25rem var(--gap);
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .adm-header--tools {
    justify-content: flex-end;
  }
  .adm-header__right {
    display: flex;
    align-items: center;
    gap: 1.5rem;
  }
  .adm-header__logout {
    font-size: var(--size-xs);
    letter-spacing: 0.15em;
    text-transform: uppercase;
    color: var(--grey-600);
    border-bottom: 1px solid transparent;
    padding-bottom: 1px;
    transition: color 200ms ease, border-color 200ms ease;
    cursor: pointer;
    background: none;
    border-top: none;
    border-left: none;
    border-right: none;
    font-family: var(--font);
  }
  .adm-header__logout:hover { color: var(--black); border-bottom-color: var(--black); }

  .adm-header__save {
    background: var(--black);
    color: var(--white);
    border: none;
    padding: 0.5rem 1rem;
    font-size: var(--size-xs);
    letter-spacing: 0.1em;
    text-transform: uppercase;
    cursor: pointer;
    transition: opacity 200ms ease;
    border-radius: 4px;
    font-family: var(--font);
  }
  .adm-header__save:hover { opacity: 0.8; }

  /* Search Bar */
  .adm-search {
    margin: 2rem auto 2.5rem auto;
    padding: 0 var(--gap);
    max-width: 1200px;
    width: 100%;
  }
  .adm-search__input {
    width: 100%;
    max-width: 400px;
    padding: 0.85rem 1rem;
    font-family: var(--font);
    font-size: var(--size-sm);
    color: var(--black);
    border: 1px solid var(--grey-200);
    outline: none;
    transition: border-color 200ms ease;
  }
  .adm-search__input:focus { border-color: var(--black); }
  .adm-search__input::placeholder { color: var(--grey-400); letter-spacing: 0.05em; }

  /* Toggle Switcher */
  .adm-toggle-container {
    margin-top: 1.5rem;
    padding-top: 1.5rem;
    border-top: 1px solid var(--grey-200);
  }
  .adm-toggle-label-text {
    font-size: var(--size-xs);
    color: var(--grey-400);
    letter-spacing: 0.1em;
    text-transform: uppercase;
    margin-bottom: 0.8rem;
    display: block;
  }
  .adm-toggle {
    position: relative;
    width: 54px;
    height: 30px;
    cursor: pointer;
    display: inline-block;
  }
  .adm-toggle input {
    opacity: 0;
    width: 0;
    height: 0;
    position: absolute;
  }
  .adm-toggle__track {
    position: absolute;
    inset: 0;
    background: var(--grey-200);
    border-radius: 30px;
    transition: background 250ms ease;
  }
  .adm-toggle input:checked + .adm-toggle__track { background: #22c55e; }
  .adm-toggle__thumb {
    position: absolute;
    top: 3px;
    left: 3px;
    width: 24px;
    height: 24px;
    background: var(--white);
    border-radius: 50%;
    box-shadow: 0 1px 4px rgba(0,0,0,0.18);
    transition: transform 250ms ease;
    pointer-events: none;
  }
  .adm-toggle input:checked ~ .adm-toggle__thumb { transform: translateX(24px); }

  /* Historial Dropdown */
  .adm-history {
    position: absolute;
    top: 3.5rem;
    right: 1.5rem;
    width: 320px;
    background: var(--white);
    border: 1px solid var(--grey-200);
    box-shadow: 0 4px 12px rgba(0,0,0,0.08);
    z-index: 100;
    max-height: 400px;
    overflow-y: auto;
    font-family: var(--font);
  }
  .adm-history__header {
    padding: 1rem;
    border-bottom: 1px solid var(--grey-200);
    font-size: var(--size-xs);
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--black);
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .adm-history__close {
    background: none;
    border: none;
    cursor: pointer;
    color: var(--grey-400);
  }
  .adm-history__close:hover { color: var(--black); }
  .adm-history__list { list-style: none; padding: 0; margin: 0; }
  .adm-history__item {
    padding: 1rem;
    border-bottom: 1px solid var(--grey-200);
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
  }
  .adm-history__info { display: flex; flex-direction: column; gap: 0.3rem; }
  .adm-history__user { font-weight: 600; text-transform: capitalize; color: var(--black); }
  .adm-history__date { font-size: 0.75rem; color: var(--grey-400); }
  .adm-history__text { font-size: var(--size-xs); color: var(--grey-600); line-height: 1.4; }
  .adm-history__undo {
    background: none;
    border: 1px solid var(--grey-200);
    padding: 0.25rem 0.5rem;
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    cursor: pointer;
    transition: all 0.2s ease;
  }
  .adm-history__undo:hover { background: var(--grey-100); border-color: var(--black); }
  .adm-history__empty {
    padding: 2rem 1rem;
    text-align: center;
    font-size: var(--size-sm);
    color: var(--grey-400);
  }
  .adm-history__more {
    display: block;
    text-align: center;
    padding: 1rem;
    font-size: var(--size-xs);
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--black);
    text-decoration: none;
    background: var(--grey-100);
    border-top: 1px solid var(--grey-200);
  }
  .adm-history__more:hover { background: var(--grey-200); }

  /* Toast */
  .adm-toast {
    position: fixed;
    bottom: 1.5rem;
    right: 1.5rem;
    z-index: 500;
    padding: 0.85rem 1.25rem;
    font-family: var(--font);
    font-size: var(--size-xs);
    letter-spacing: 0.1em;
    text-transform: uppercase;
    border: 1px solid;
    animation: adm-slide-in 0.2s ease;
    max-width: 280px;
    background: var(--white);
  }
  .adm-toast.success { border-color: #22c55e; color: #16a34a; }
  .adm-toast.error   { border-color: #c0392b; color: #c0392b; }

  @keyframes adm-slide-in {
    from { transform: translateY(8px); opacity: 0; }
    to   { transform: translateY(0);   opacity: 1; }
  }

  /* Inventory button on product cards */
  /* ── Editar ficha de producto ─────────────────────────────────────────── */
  .adm-edit-backdrop {
    position: fixed; inset: 0; background: rgba(0, 0, 0, 0.45);
    display: flex; align-items: center; justify-content: center;
    padding: 1rem; z-index: 300;
  }
  .adm-edit {
    width: min(560px, 100%); max-height: calc(100vh - 2rem); overflow-y: auto;
    background: var(--white); border: 1px solid var(--grey-200); padding: 1.25rem;
    display: flex; flex-direction: column; gap: 0.85rem;
  }
  .adm-edit__title { font-size: var(--size-lg); letter-spacing: 0.04em; text-transform: uppercase; }
  .adm-edit__grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; }
  .adm-edit__field { display: flex; flex-direction: column; gap: 0.25rem; }
  .adm-edit__label {
    font-size: 0.6rem; letter-spacing: 0.12em; text-transform: uppercase; color: var(--grey-600);
  }
  .adm-edit__input, .adm-edit__select, .adm-edit__textarea {
    width: 100%; border: 1px solid var(--grey-200); background: var(--white);
    font-family: var(--font); font-size: var(--size-sm); padding: 0.6rem 0.7rem; outline: none;
  }
  .adm-edit__textarea { min-height: 80px; resize: vertical; }
  .adm-edit__input:focus, .adm-edit__select:focus, .adm-edit__textarea:focus { border-color: var(--black); }
  .adm-edit__sizes { display: flex; flex-wrap: wrap; gap: 0.4rem; }
  .adm-edit__size {
    padding: 0.35rem 0.7rem; border: 1px solid var(--grey-200); background: var(--white);
    font-size: 0.65rem; letter-spacing: 0.1em; cursor: pointer;
  }
  .adm-edit__size--on { border-color: var(--black); background: var(--black); color: var(--white); }
  .adm-edit__actions { display: flex; justify-content: flex-end; gap: 0.5rem; }
  .adm-edit__btn {
    padding: 0.6rem 1.1rem; border: 1px solid var(--grey-200); background: var(--white);
    font-family: var(--font); font-size: 0.65rem; letter-spacing: 0.12em;
    text-transform: uppercase; cursor: pointer;
  }
  .adm-edit__btn--primary { background: var(--black); color: var(--white); border-color: var(--black); }
  .adm-edit__btn:disabled { opacity: 0.5; cursor: default; }
  .adm-edit__note { font-size: 0.65rem; color: var(--grey-600); line-height: 1.5; }

  .adm-edit-btn {
    position: absolute;
    bottom: 0.6rem;
    right: 0.6rem;
    z-index: 10;
    padding: 0.3rem 0.65rem;
    background: rgba(255, 255, 255, 0.92);
    backdrop-filter: blur(4px);
    border: 1px solid var(--grey-200);
    font-family: var(--font);
    font-size: 0.6rem;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--black);
    cursor: pointer;
    opacity: 0;
    transition: background 200ms ease, border-color 200ms ease, opacity 200ms ease;
  }
  .product-card:hover .adm-edit-btn { opacity: 1; }
  .adm-edit-btn:hover { background: var(--black); color: var(--white); border-color: var(--black); }
  @media (hover: none) { .adm-edit-btn { opacity: 1; } }

  .adm-inv-btn {
    position: absolute;
    bottom: 0.6rem;
    left: 0.6rem;
    z-index: 10;
    padding: 0.3rem 0.65rem;
    background: rgba(255, 255, 255, 0.92);
    backdrop-filter: blur(4px);
    border: 1px solid var(--grey-200);
    font-family: var(--font);
    font-size: 0.6rem;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--black);
    cursor: pointer;
    transition: background 200ms ease, border-color 200ms ease;
    opacity: 0;
    transform: translateY(4px);
  }
  .product-card:hover .adm-inv-btn {
    opacity: 1;
    transform: translateY(0);
    transition: opacity 200ms ease, transform 200ms ease, background 200ms ease;
  }
  .adm-inv-btn:hover {
    background: var(--white);
    border-color: var(--black);
  }
`

// ── Cinta de administrador ──────────────────────────────────────────────────────
function AdminBanner() {
  const msg = '⚠ MODO ADMINISTRADOR'
  return (
    <div className="adm-banner">
      <div className="adm-banner-track">
        <span>{msg}</span>
        <span>{msg}</span>
        <span>{msg}</span>
        <span>{msg}</span>
      </div>
    </div>
  )
}

// ── Toast ──────────────────────────────────────────────────────────────────────
function Toast({ msg, type, onDone }) {
  useEffect(() => {
    const t = setTimeout(onDone, 2800)
    return () => clearTimeout(t)
  }, [onDone])
  return <div className={`adm-toast ${type}`}>{msg}</div>
}

// ── Admin Panel (Contenedor Principal) ─────────────────────────────────────────
/**
 * Editar la ficha de un producto sin borrarlo y volver a subirlo.
 *
 * Guarda directo contra la base (PUT /admin/products/{id}), no pasa por el
 * borrador de "Guardar (n)": ese flujo es solo para el interruptor de
 * disponible/agotada.
 *
 * El stock no se toca aqui — eso sigue en "Inventario" —, ni la imagen, ni la
 * referencia, ni el precio de coste, ni el drop del producto.
 */
function ProductEditModal({ producto, onCancel, onSaved, onError }) {
  const [form, setForm] = useState(() => ({
    nombre: producto.nombre || '',
    precio: producto.precio ?? 0,
    categoria: producto.categoria || 'sin_categoria',
    genero: producto.genero || 'mujer',
    marca: producto.marca || '',
    descripcion: producto.descripcion || '',
    tallas: [...(producto.tallas || [])],
    disponible: Boolean(producto.disponible),
  }))
  const [saving, setSaving] = useState(false)

  const set = (campo, valor) => setForm(prev => ({ ...prev, [campo]: valor }))
  const toggleTalla = (talla) => setForm(prev => {
    if (prev.tallas.includes(talla)) {
      return { ...prev, tallas: prev.tallas.filter(t => t !== talla) }
    }
    // Se reordena por el orden canonico, pero las tallas que no estan en
    // TALLAS_GLOBALES (p. ej. "UNICA", del importador) se conservan al final.
    const conocidas = TALLAS_GLOBALES.filter(t => t === talla || prev.tallas.includes(t))
    const otras = prev.tallas.filter(t => !TALLAS_GLOBALES.includes(t))
    return { ...prev, tallas: [...conocidas, ...otras] }
  })

  const precioValido = form.precio !== '' && Number(form.precio) >= 0 && !Number.isNaN(Number(form.precio))
  const puedeGuardar = form.nombre.trim() !== '' && precioValido && !saving

  async function handleSave() {
    if (!puedeGuardar) return
    setSaving(true)
    try {
      const guardado = await adminUpdateProduct(producto.id, {
        ...form,
        nombre: form.nombre.trim(),
        precio: Number(form.precio),
        marca: form.marca.trim(),
        // La imagen se mantiene: este formulario no la cambia.
        imagen: producto.imagen || '',
      })
      onSaved(guardado)
    } catch (e) {
      onError(e.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="adm-edit-backdrop" onClick={onCancel}>
      <div className="adm-edit" onClick={e => e.stopPropagation()}>
        <p className="adm-edit__title">Editar {producto.id}</p>

        <div className="adm-edit__field">
          <label className="adm-edit__label" htmlFor="adm-edit-nombre">Nombre</label>
          <input
            id="adm-edit-nombre" className="adm-edit__input" value={form.nombre}
            onChange={e => set('nombre', e.target.value)}
          />
        </div>

        <div className="adm-edit__grid">
          <div className="adm-edit__field">
            <label className="adm-edit__label" htmlFor="adm-edit-precio">Precio (USD)</label>
            <input
              id="adm-edit-precio" className="adm-edit__input" type="number" min="0" step="0.01"
              value={form.precio} onChange={e => set('precio', e.target.value)}
            />
          </div>
          <div className="adm-edit__field">
            <label className="adm-edit__label" htmlFor="adm-edit-marca">Marca</label>
            <input
              id="adm-edit-marca" className="adm-edit__input" value={form.marca}
              onChange={e => set('marca', e.target.value)}
            />
          </div>
          <div className="adm-edit__field">
            <label className="adm-edit__label" htmlFor="adm-edit-genero">Genero</label>
            <select
              id="adm-edit-genero" className="adm-edit__select" value={form.genero}
              onChange={e => set('genero', e.target.value)}
            >
              <option value="mujer">Mujer</option>
              <option value="hombre">Hombre</option>
              <option value="unisex">Unisex</option>
            </select>
          </div>
          <div className="adm-edit__field">
            <label className="adm-edit__label" htmlFor="adm-edit-categoria">Categoria</label>
            <input
              id="adm-edit-categoria" className="adm-edit__input" value={form.categoria}
              onChange={e => set('categoria', e.target.value)}
            />
          </div>
        </div>

        <div className="adm-edit__field">
          <span className="adm-edit__label">Tallas de la ficha</span>
          <div className="adm-edit__sizes">
            {TALLAS_GLOBALES.map(talla => (
              <button
                key={talla} type="button"
                className={`adm-edit__size ${form.tallas.includes(talla) ? 'adm-edit__size--on' : ''}`}
                onClick={() => toggleTalla(talla)}
              >
                {talla}
              </button>
            ))}
          </div>
          <p className="adm-edit__note">
            Son las tallas que lista la ficha. El stock real de cada color se cambia en "Inventario".
          </p>
        </div>

        <div className="adm-edit__field">
          <label className="adm-edit__label" htmlFor="adm-edit-desc">Descripcion</label>
          <textarea
            id="adm-edit-desc" className="adm-edit__textarea" value={form.descripcion}
            onChange={e => set('descripcion', e.target.value)}
          />
        </div>

        <label className="adm-edit__note" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <input
            type="checkbox" checked={form.disponible}
            onChange={e => set('disponible', e.target.checked)}
          />
          Visible en la tienda
        </label>

        <p className="adm-edit__note">
          Los cambios se publican al guardar. La imagen, la referencia, el precio de coste y el drop
          del producto no se tocan.
        </p>

        <div className="adm-edit__actions">
          <button className="adm-edit__btn" onClick={onCancel} disabled={saving}>Cancelar</button>
          <button className="adm-edit__btn adm-edit__btn--primary" onClick={handleSave} disabled={!puedeGuardar}>
            {saving ? 'Guardando...' : 'Guardar cambios'}
          </button>
        </div>
      </div>
    </div>
  )
}


function AdminPanel({ active = true, catalogRevision = 0, usuario, onCatalogChanged }) {
  const [productos, setProductos] = useState([])
  const [selectedProduct, setSelectedProduct] = useState(null)
  const [productInventory, setProductInventory] = useState(null) // inventario real del producto seleccionado
  const [loadingInventory, setLoadingInventory] = useState(false)
  const [loading, setLoading] = useState(true)
  const [searchTerm, setSearchTerm] = useState('')
  const [history, setHistory] = useState([])
  const [pendingEvents, setPendingEvents] = useState([])
  const [showHistory, setShowHistory] = useState(false)
  const [toast, setToast] = useState(null)
  const [error, setError] = useState(null)
  const [inventoryProduct, setInventoryProduct] = useState(null)
  const [editingProduct, setEditingProduct] = useState(null)
  const [loadedRevision, setLoadedRevision] = useState(null)

  const showToast = useCallback((msg, type = 'success') => {
    setToast({ msg, type, key: Date.now() })
  }, [])

  const fetchHistory = useCallback(async () => {
    try {
      const data = await adminFetchHistory()
      setHistory(data)
    } catch (e) {
      console.error('Error cargando historial', e)
    }
  }, [])

  const loadAdminData = useCallback(async () => {
    setLoading(true)
    try {
      const [prods] = await Promise.all([adminFetchProducts(), fetchHistory()])
      setProductos(prods)
      setLoadedRevision(catalogRevision)
      setError(null)
    } catch (e) {
      showToast(e.message, 'error')
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [catalogRevision, fetchHistory, showToast])

  useEffect(() => {
    if (!active) return
    if (loadedRevision === catalogRevision) return
    if (pendingEvents.length > 0) return
    loadAdminData()
  }, [active, catalogRevision, loadedRevision, pendingEvents.length, loadAdminData])

  // Cargar inventario real cuando se selecciona un producto
  useEffect(() => {
    if (!selectedProduct) {
      setProductInventory(null)
      return
    }
    setLoadingInventory(true)
    adminFetchInventory(selectedProduct.id)
      .then(data => setProductInventory(data.variantes || []))
      .catch(() => setProductInventory([]))
      .finally(() => setLoadingInventory(false))
  }, [selectedProduct])

  const handleToggle = useCallback((producto, nuevoEstado) => {
    setProductos(prev =>
      prev.map(p => p.id === producto.id ? { ...p, disponible: nuevoEstado } : p)
    )
    setSelectedProduct(prev => prev && prev.id === producto.id ? { ...prev, disponible: nuevoEstado } : prev)

    const accionText = nuevoEstado ? 'disponible' : 'agotada'
    const newEvent = {
      id: crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).substring(2),
      productoId: producto.id,
      nombre: producto.nombre,
      estadoAnterior: producto.disponible,
      nuevoEstado: nuevoEstado,
      usuario: usuario,
      fecha_hora: new Date().toISOString(),
      mensaje: `${producto.nombre} marcada como ${accionText} (Borrador)`
    }
    setPendingEvents(prev => [newEvent, ...prev])
    showToast(`${producto.nombre} — ${accionText}`, 'success')
  }, [showToast, usuario])

  const handleProductSaved = useCallback((guardado) => {
    setProductos(prev => prev.map(p => (p.id === guardado.id ? { ...p, ...guardado } : p)))
    setSelectedProduct(prev => (prev && prev.id === guardado.id ? { ...prev, ...guardado } : prev))
    setEditingProduct(null)
    onCatalogChanged?.()
    showToast(`${guardado.nombre} actualizada`, 'success')
  }, [onCatalogChanged, showToast])

  const handleUndo = useCallback((itemHistorial) => {
    handleToggle({
      id: itemHistorial.productoId,
      nombre: itemHistorial.nombre,
      disponible: itemHistorial.nuevoEstado
    }, itemHistorial.estadoAnterior)
  }, [handleToggle])

  const handleSave = useCallback(async () => {
    if (pendingEvents.length === 0) return
    try {
      await adminPublishDraft(productos, pendingEvents)
      setPendingEvents([])
      await fetchHistory()
      onCatalogChanged?.()
      showToast('Cambios guardados en producción', 'success')
      setShowHistory(false)
    } catch (e) {
      showToast(e.message, 'error')
    }
  }, [pendingEvents, productos, fetchHistory, onCatalogChanged, showToast])

  const combinedHistory = [...pendingEvents, ...history]

  const listaFiltrada = productos.filter(p => {
    if (!searchTerm) return true
    const term = searchTerm.toLowerCase()
    return (p.id && p.id.toLowerCase().includes(term)) ||
      (p.nombre && p.nombre.toLowerCase().includes(term))
  })

  const lista = [...listaFiltrada].sort((a, b) => {
    if (a.disponible === b.disponible) return 0
    return a.disponible ? -1 : 1
  })

  return (
    <>
      <AdminBanner />
      <header className="adm-header adm-header--tools" style={{ position: 'relative' }}>
        <div className="adm-header__right">
          {pendingEvents.length > 0 && (
            <button className="adm-header__save" onClick={handleSave}>
              Guardar ({pendingEvents.length})
            </button>
          )}
          <Link
            to="/import"
            className="adm-header__logout"
            style={{ textDecoration: 'none', display: 'inline-flex', alignItems: 'center' }}
          >
            + Productos
          </Link>
          <button className="adm-header__logout" onClick={() => setShowHistory(!showHistory)}>
            Cambios ({pendingEvents.length > 0 ? '*' : ''}{combinedHistory.length})
          </button>
        </div>

        {showHistory && (
          <div className="adm-history">
            <div className="adm-history__header">
              <span>Cambios</span>
              <button className="adm-history__close" onClick={() => setShowHistory(false)}>✕</button>
            </div>
            {combinedHistory.length === 0 ? (
              <div className="adm-history__empty">No hay cambios recientes</div>
            ) : (
              <>
                <ul className="adm-history__list">
                  {combinedHistory.slice(0, 10).map(h => {
                    const dateObj = new Date(h.fecha_hora)
                    const dateStr = dateObj.toLocaleDateString() + ' ' + dateObj.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
                    const tipo = h.tipo || 'disponibilidad'
                    const tipoBadge = { inventario: '📦', importacion: '📥', disponibilidad: '' }[tipo] || ''
                    return (
                      <li key={h.id} className="adm-history__item">
                        <div className="adm-history__info">
                          <span className="adm-history__text">
                            {tipoBadge && <span style={{ marginRight: '0.3rem' }}>{tipoBadge}</span>}
                            <span className="adm-history__user">{h.usuario}</span>: {h.mensaje}
                          </span>
                          <span className="adm-history__date">{dateStr}</span>
                        </div>
                        <button className="adm-history__undo" onClick={() => handleUndo(h)}>
                          Deshacer
                        </button>
                      </li>
                    )
                  })}
                </ul>
                <Link to="/admin/cambios" className="adm-history__more">Ver historial completo →</Link>
              </>
            )}
          </div>
        )}
      </header>

      {loading ? (
        <div className="page-state">Cargando catálogo…</div>
      ) : error ? (
        <main className="catalog-page" style={{ paddingTop: '2rem' }}>
          <div className="no-results" style={{ color: '#c0392b' }}>
            <p>Error de conexión con el servidor: {error}</p>
            <p style={{ fontSize: '0.85rem', marginTop: '0.5rem', color: 'var(--grey-400)' }}>
              Asegúrate de que VITE_API_URL esté configurada en Vercel y de que tu sesión de admin siga activa.
            </p>
          </div>
        </main>
      ) : selectedProduct ? (
        <main className="product-page">
          <div className={`product-page__img-wrap ${!selectedProduct.disponible ? 'sold-out' : ''}`}>
            <img
              src={selectedProduct.imagen}
              alt={selectedProduct.nombre}
              onError={e => { e.target.style.visibility = 'hidden' }}
            />
            {!selectedProduct.disponible && <div className="sold-out-overlay">Agotado</div>}
          </div>

          <div className="product-page__info">
            <button className="product-page__back" onClick={() => setSelectedProduct(null)}>
              ← Volver al catálogo
            </button>

            <h1 className="product-page__name">{selectedProduct.nombre}</h1>
            <p className="product-page__price">{formatPrice(selectedProduct.precio)}</p>
            <button
              className="adm-edit__btn"
              style={{ alignSelf: 'flex-start', margin: '0.25rem 0 0.75rem' }}
              onClick={() => setEditingProduct(selectedProduct)}
            >
              Editar ficha
            </button>
            <p className="product-page__description">{selectedProduct.descripcion}</p>

            <div className="product-page__sizes">
              <span className="product-page__sizes-label">Tallas disponibles</span>
              <div className="product-page__sizes-row">
                {loadingInventory ? (
                  <span style={{ fontSize: 'var(--size-xs)', color: 'var(--grey-400)', letterSpacing: '0.08em' }}>Cargando...</span>
                ) : productInventory && productInventory.length > 0 ? (
                  TALLAS_GLOBALES.map(t => {
                    const totalStock = productInventory.reduce((acc, v) => acc + (v.tallas?.[t] ?? 0), 0)
                    const isAvailable = totalStock > 0
                    return (
                      <button
                        key={t}
                        disabled
                        className={`size-tag ${isAvailable ? 'size-tag--available' : 'size-tag--unavailable'}`}
                        title={isAvailable ? `${totalStock} uds. en stock` : 'Sin stock'}
                      >
                        {t}
                      </button>
                    )
                  })
                ) : (
                  (selectedProduct.tallas || []).map(t => (
                    <button key={t} disabled className="size-tag size-tag--unavailable">{t}</button>
                  ))
                )}
              </div>
            </div>

            <div className="adm-toggle-container">
              <span className="adm-toggle-label-text">¿Está disponible este artículo?</span>
              <label className="adm-toggle" aria-label="Disponible">
                <input
                  type="checkbox"
                  checked={selectedProduct.disponible}
                  onChange={() => handleToggle(selectedProduct, !selectedProduct.disponible)}
                />
                <span className="adm-toggle__track" />
                <span className="adm-toggle__thumb" />
              </label>
            </div>
          </div>
        </main>
      ) : (
        <main className="catalog-page" style={{ paddingTop: '0' }}>
          <div className="adm-search">
            <input
              type="text"
              className="adm-search__input"
              placeholder="Buscar por ID o Nombre..."
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
            />
          </div>
          {lista.length > 0 ? (
            <div className="product-grid">
              {lista.map(p => (
                <article
                  key={p.id}
                  className="product-card"
                  onClick={() => setSelectedProduct(p)}
                  onKeyDown={e => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      setSelectedProduct(p)
                    }
                  }}
                  role="button"
                  tabIndex={0}
                >
                  <div className={`product-card__img-wrap ${!p.disponible ? 'sold-out' : ''}`}>
                    <img
                      src={p.imagen}
                      alt={p.nombre}
                      loading="lazy"
                      onError={e => { e.target.style.visibility = 'hidden' }}
                    />
                    {!p.disponible && <div className="sold-out-overlay">Agotado</div>}
                    <button
                      className="adm-inv-btn"
                      onClick={(e) => { e.stopPropagation(); setInventoryProduct(p) }}
                    >
                      Inventario
                    </button>
                    <button
                      className="adm-edit-btn"
                      onClick={(e) => { e.stopPropagation(); setEditingProduct(p) }}
                      title="Editar nombre, precio, tallas..."
                    >
                      Editar
                    </button>
                  </div>
                  <div className="product-card__info">
                    <p className="product-card__name">{p.nombre}</p>
                    {p.disponible
                      ? <p className="product-card__price">{formatPrice(p.precio)}</p>
                      : <p className="product-card__unavailable">No disponible</p>
                    }
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="no-results">
              <p>Sin productos en el catálogo.</p>
            </div>
          )}
        </main>
      )}

      {editingProduct && (
        <ProductEditModal
          producto={editingProduct}
          onCancel={() => setEditingProduct(null)}
          onSaved={handleProductSaved}
          onError={(msg) => showToast(msg, 'error')}
        />
      )}

      {toast && (
        <Toast
          key={toast.key}
          msg={toast.msg}
          type={toast.type}
          onDone={() => setToast(null)}
        />
      )}

      {inventoryProduct && (
        <InventoryModal
          product={inventoryProduct}
          usuario={usuario}
          onClose={() => setInventoryProduct(null)}
          onSaved={() => {
            showToast(`Inventario de ${inventoryProduct.nombre} guardado`, 'success')
            onCatalogChanged?.()
          }}
        />
      )}
    </>
  )
}

// ── Componente principal ───────────────────────────────────────────────────────
export default function Admin({ active = true, catalogRevision = 0, usuario = 'admin', onCatalogChanged }) {
  return (
    <>
      <style>{css}</style>
      <AdminPanel
        active={active}
        catalogRevision={catalogRevision}
        usuario={usuario}
        onCatalogChanged={onCatalogChanged}
      />
    </>
  )
}
