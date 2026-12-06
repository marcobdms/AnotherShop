/**
 * Instagram.jsx — publicar el catalogo en Instagram.
 *
 * El backend arma los posts (foto + texto con precio y tallas con stock) a
 * partir del catalogo. Aqui se revisan y se publican de uno en uno o en lote.
 * Instagram permite unas 100 publicaciones por API cada 24 h, pero publicar de
 * golpe parece spam: se recomienda ir en lotes pequenos.
 */
import { useCallback, useEffect, useState } from 'react'
import {
  instagramDrafts,
  instagramHistory,
  instagramPublish,
  instagramPublishBatch,
  instagramStatus,
} from './api/catalog'
import { CrmSpinner } from './CrmChrome'

const css = `
  .ig-wrap { padding: 1.5rem 2rem 4rem; max-width: 64rem; }
  .ig-title { margin: 0 0 0.35rem; font-size: 1rem; font-weight: 600; }
  .ig-sub { margin: 0 0 1.25rem; color: var(--grey-400); font-size: 0.78rem; line-height: 1.6; }
  .ig-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; margin-bottom: 1rem; }
  .ig-bar select { border: 1px solid var(--grey-200); padding: 0.4rem 0.5rem; font: inherit; font-size: 0.8rem; }
  .ig-msg { font-size: 0.78rem; margin: 0 0 0.75rem; }
  .ig-msg.ok { color: #15803d; }
  .ig-msg.err { color: #b91c1c; }
  .ig-card { display: grid; grid-template-columns: 6rem 1fr auto; gap: 1rem; align-items: start;
    border: 1px solid var(--grey-200); background: var(--white); padding: 0.85rem; margin-bottom: 0.6rem; }
  .ig-card img { width: 6rem; aspect-ratio: 4 / 5; object-fit: cover; background: #f2f2f2; }
  .ig-card h3 { margin: 0 0 0.25rem; font-size: 0.85rem; font-weight: 600; }
  .ig-card pre { margin: 0.4rem 0 0; white-space: pre-wrap; font: inherit; font-size: 0.75rem; color: var(--grey-600); }
  .ig-tag { font-size: 0.65rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--grey-400); }
  .ig-done { color: #15803d; }
  .ig-skip summary { cursor: pointer; font-size: 0.78rem; color: var(--grey-600); margin-top: 1rem; }
  .ig-skip li { font-size: 0.75rem; color: var(--grey-600); margin: 0.2rem 0; }
  .ig-hist-btn.bad { color: #b91c1c; border-color: #b91c1c; }
  .ig-modal { position: fixed; inset: 0; z-index: 200; background: rgba(0,0,0,0.45);
    display: flex; align-items: center; justify-content: center; padding: 1rem; }
  .ig-modal__box { background: var(--white); width: min(42rem, 100%); max-height: 85vh; display: flex; flex-direction: column; }
  .ig-modal__head { display: flex; align-items: center; justify-content: space-between;
    padding: 0.85rem 1rem; border-bottom: 1px solid var(--grey-200); }
  .ig-modal__head h3 { margin: 0; font-size: 0.9rem; font-weight: 600; }
  .ig-modal__body { overflow: auto; padding: 0.5rem 1rem 1rem; }
  .ig-row { border-bottom: 1px solid var(--grey-200); padding: 0.55rem 0; }
  .ig-row__top { display: flex; align-items: center; gap: 0.6rem; width: 100%; background: none; border: 0;
    padding: 0; font: inherit; font-size: 0.8rem; text-align: left; cursor: pointer; color: inherit; }
  .ig-row__mark { width: 1.1rem; font-weight: 700; flex: none; }
  .ig-row__mark.ok { color: #15803d; }
  .ig-row__mark.bad { color: #b91c1c; }
  .ig-row__name { flex: 1 1 auto; }
  .ig-row__date { color: var(--grey-400); font-size: 0.72rem; flex: none; }
  .ig-row__detail { margin: 0.45rem 0 0 1.7rem; font-size: 0.75rem; color: var(--grey-600); line-height: 1.5; word-break: break-word; }
  .ig-row__detail.bad { color: #b91c1c; }
  @media (max-width: 40rem) { .ig-card { grid-template-columns: 4.5rem 1fr; } .ig-card img { width: 4.5rem; } }
`

export default function Instagram({ active, usuario }) {
  const [data, setData] = useState(null)
  const [estado, setEstado] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [cantidad, setCantidad] = useState(3)
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')
  const [historial, setHistorial] = useState([])
  const [verHistorial, setVerHistorial] = useState(false)
  const [abierto, setAbierto] = useState(null)

  const cargar = useCallback(() => {
    setError('')
    return instagramDrafts()
      .then(setData)
      .catch(err => setError(err.message))
      .finally(() => setCargando(false))
  }, [])

  const cargarHistorial = useCallback(() => {
    return instagramHistory()
      .then(setHistorial)
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (active && !data) {
      cargar()
      cargarHistorial()
    }
  }, [active, data, cargar, cargarHistorial])

  if (!active) return null

  async function comprobar() {
    setError('')
    setOk('')
    try {
      const s = await instagramStatus()
      setEstado(s)
      if (!s.id_coincide) setError('El token es de una cuenta distinta a INSTAGRAM_USER_ID.')
    } catch (err) {
      setError(err.message)
    }
  }

  async function publicarUno(draft) {
    if (!window.confirm(`Publicar "${draft.nombre}" en Instagram ahora?`)) return
    setOcupado(true)
    setError('')
    setOk('')
    try {
      await instagramPublish(draft.producto_id, usuario)
      setOk(`Publicado: ${draft.nombre}`)
      await cargar()
      cargarHistorial()
    } catch (err) {
      setError(err.message)
      cargarHistorial()
    } finally {
      setOcupado(false)
    }
  }

  async function publicarLote() {
    if (!window.confirm(`Publicar los siguientes ${cantidad} productos pendientes en Instagram?`)) return
    setOcupado(true)
    setError('')
    setOk('')
    try {
      const r = await instagramPublishBatch(Number(cantidad), usuario)
      const fallo = r.fallos?.[0]
      setOk(`Publicados: ${r.publicados.length}. Pendientes: ${r.pendientes_restantes}.`)
      if (fallo) setError(`Se detuvo en el producto ${fallo.producto_id}: ${fallo.error}`)
      if (r.aviso) setError(prev => prev || r.aviso)
      await cargar()
      cargarHistorial()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  const pendientes = data?.borradores.filter(d => !d.publicado).length ?? 0
  const errores = historial.filter(h => !h.ok).length
  const ultimoFallo = historial.length > 0 && !historial[0].ok

  return (
    <div className="ig-wrap">
      <style>{css}</style>
      <h2 className="ig-title">Instagram</h2>
      <p className="ig-sub">
        Solo se preparan productos disponibles con stock registrado y foto. El texto incluye precio y las tallas
        que tienen stock (sin cantidades). Publica en lotes pequenos: de golpe parece spam.
      </p>

      <div className="ig-bar">
        <button className="crm-btn" onClick={comprobar} disabled={ocupado}>Comprobar conexion</button>
        <button
          className={`crm-btn ig-hist-btn${ultimoFallo ? ' bad' : ''}`}
          onClick={() => { setVerHistorial(true); cargarHistorial() }}
        >
          {ultimoFallo ? '✗ ' : ''}Historial ({historial.length}{errores ? `, ${errores} con error` : ''})
        </button>
        <select value={cantidad} onChange={e => setCantidad(e.target.value)} disabled={ocupado}>
          {[1, 3, 5].map(n => <option key={n} value={n}>{n} a la vez</option>)}
        </select>
        <button className="crm-btn crm-btn--primary" onClick={publicarLote} disabled={ocupado || pendientes === 0}>
          {ocupado ? 'Publicando...' : `Publicar siguientes (${pendientes} pendientes)`}
        </button>
      </div>

      {estado && (
        <p className="ig-msg ok">
          Cuenta @{estado.username} ({estado.account_type}). Publicaciones en las ultimas 24 h:{' '}
          {estado.publicaciones_24h ?? '?'} de {estado.limite_24h ?? '?'}.
        </p>
      )}
      {ok && <p className="ig-msg ok">{ok}</p>}
      {error && <p className="ig-msg err">{error}</p>}

      {cargando ? <CrmSpinner /> : data?.borradores.map(draft => (
        <div className="ig-card" key={draft.producto_id}>
          <img src={draft.miniatura} alt="" loading="lazy" />
          <div>
            <h3>{draft.nombre}</h3>
            <span className="ig-tag">
              {draft.tipo === 'CAROUSEL' ? `Carrusel (${draft.imagenes.length})` : 'Imagen'} · ref {draft.ref}
            </span>
            <pre>{draft.caption}</pre>
          </div>
          <div>
            {draft.publicado ? (
              <a className="ig-done" href={draft.permalink || '#'} target="_blank" rel="noreferrer">Publicado</a>
            ) : (
              <button className="crm-btn" onClick={() => publicarUno(draft)} disabled={ocupado}>Publicar</button>
            )}
          </div>
        </div>
      ))}

      {verHistorial && (
        <div className="ig-modal" onClick={() => setVerHistorial(false)}>
          <div className="ig-modal__box" onClick={e => e.stopPropagation()}>
            <div className="ig-modal__head">
              <h3>Historial de publicaciones</h3>
              <button className="crm-btn" onClick={() => setVerHistorial(false)}>Cerrar</button>
            </div>
            <div className="ig-modal__body">
              {historial.length === 0 && <p className="ig-sub">Todavia no hay intentos.</p>}
              {historial.map(h => (
                <div className="ig-row" key={h.id}>
                  <button className="ig-row__top" onClick={() => setAbierto(abierto === h.id ? null : h.id)}>
                    <span className={`ig-row__mark ${h.ok ? 'ok' : 'bad'}`}>{h.ok ? '✓' : '✗'}</span>
                    <span className="ig-row__name">{h.nombre || h.producto_id}</span>
                    <span className="ig-row__date">{new Date(h.creado_en).toLocaleString('es-ES')}</span>
                  </button>
                  {abierto === h.id && (
                    <div className={`ig-row__detail${h.ok ? '' : ' bad'}`}>
                      {h.ok ? (
                        <>
                          Publicado por {h.usuario || 'admin'}.{' '}
                          {h.detalle?.permalink && (
                            <a href={h.detalle.permalink} target="_blank" rel="noreferrer">Ver en Instagram</a>
                          )}
                        </>
                      ) : (
                        <>No se publico ({h.usuario || 'admin'}): {h.detalle?.error || 'error desconocido'}</>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {data?.omitidos?.length > 0 && (
        <details className="ig-skip">
          <summary>{data.omitidos.length} productos no se publican (agotados o sin stock/foto)</summary>
          <ul>
            {data.omitidos.map(o => (
              <li key={o.id}>{o.nombre} ({o.ref}): {o.motivo}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
