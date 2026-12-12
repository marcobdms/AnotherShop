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
  instagramCronGet,
  instagramCronRuns,
  instagramCronUpdate,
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
  .ig-cron { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem; margin: 0 0 1.25rem;
    padding: 0.7rem 0.9rem; border: 1px solid var(--grey-200); background: #fafafa; font-size: 0.78rem; }
  .ig-cron__dot { width: 0.5rem; height: 0.5rem; border-radius: 50%; flex: none; background: #b91c1c; }
  .ig-cron__dot.on { background: #15803d; }
  .ig-cron__text { color: var(--grey-600); }
  .ig-cron-modal__body { display: flex; flex-direction: column; gap: 1rem; }
  .ig-cron-field label { display: block; font-size: 0.75rem; font-weight: 600; margin-bottom: 0.3rem; }
  .ig-cron-field p.hint { margin: 0.3rem 0 0; font-size: 0.72rem; color: var(--grey-400); line-height: 1.5; }
  .ig-cron-horarios { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .ig-cron-horarios input[type="time"] { border: 1px solid var(--grey-200); padding: 0.3rem 0.4rem; font: inherit; }
  .ig-cron-horarios button { border: 0; background: none; color: #b91c1c; cursor: pointer; font-size: 0.85rem; }
  .ig-cron-toggle { display: flex; align-items: center; gap: 0.5rem; }
  .ig-cron-advice { background: #fff7ed; border: 1px solid #fed7aa; padding: 0.7rem 0.85rem; font-size: 0.73rem;
    color: #7c2d12; line-height: 1.6; }
  @media (max-width: 40rem) { .ig-card { grid-template-columns: 4.5rem 1fr; } .ig-card img { width: 4.5rem; } }
`

const ZONA = 'America/Caracas'

function hoyProuebaDefault() {
  const d = new Date()
  d.setHours(23, 0, 0, 0)
  if (d < new Date()) d.setDate(d.getDate() + 1)
  const pad = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

// El input datetime-local no sabe de zonas horarias: lo tratamos siempre como
// hora de pared en Venezuela (America/Caracas), igual que hace el backend.
function isoUtcAVenezuelaWallClock(isoUtc) {
  if (!isoUtc) return ''
  const partes = new Intl.DateTimeFormat('en-CA', {
    timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hour12: false,
  }).formatToParts(new Date(isoUtc))
  const get = tipo => partes.find(p => p.type === tipo)?.value
  return `${get('year')}-${get('month')}-${get('day')}T${get('hour')}:${get('minute')}`
}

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
  const [cron, setCron] = useState(null)
  const [cronRuns, setCronRuns] = useState([])
  const [editandoCron, setEditandoCron] = useState(false)
  const [cronForm, setCronForm] = useState(null)
  const [guardandoCron, setGuardandoCron] = useState(false)
  const [cronError, setCronError] = useState('')

  const cargarCron = useCallback(() => {
    return instagramCronGet().then(setCron).catch(() => {})
  }, [])

  function abrirEdicionCron() {
    setCronError('')
    setCronForm(cron ? {
      ...cron,
      horarios: [...cron.horarios],
      prueba_en: isoUtcAVenezuelaWallClock(cron.prueba_en) || hoyProuebaDefault(),
    } : null)
    setEditandoCron(true)
    instagramCronRuns(10).then(setCronRuns).catch(() => {})
  }

  function cambiarHorario(i, valor) {
    setCronForm(f => ({ ...f, horarios: f.horarios.map((h, idx) => (idx === i ? valor : h)) }))
  }

  function quitarHorario(i) {
    setCronForm(f => ({ ...f, horarios: f.horarios.filter((_, idx) => idx !== i) }))
  }

  function anadirHorario() {
    setCronForm(f => ({ ...f, horarios: [...f.horarios, '20:00'] }))
  }

  async function guardarCron() {
    setCronError('')
    const horarios = cronForm.horarios.filter(Boolean)
    if (cronForm.activo && horarios.length === 0) {
      setCronError('Agrega al menos un horario, o desactiva el cron.')
      return
    }
    setGuardandoCron(true)
    try {
      const actualizado = await instagramCronUpdate({
        activo: cronForm.activo,
        cantidad: Number(cronForm.cantidad),
        horarios,
        pruebaEn: cronForm.prueba_en || null,
      })
      setCron(actualizado)
      setEditandoCron(false)
    } catch (err) {
      setCronError(err.message)
    } finally {
      setGuardandoCron(false)
    }
  }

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

  useEffect(() => {
    if (active && !cron) cargarCron()
  }, [active, cron, cargarCron])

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

      <div className="ig-cron">
        <span className={`ig-cron__dot${cron?.activo ? ' on' : ''}`} />
        <span className="ig-cron__text">
          {cron ? (
            cron.activo
              ? `Cron activo: ${cron.cantidad} publicacion(es) a las ${cron.horarios.join(' y ')} (hora Venezuela).`
              : 'Cron desactivado.'
          ) : 'Cargando cron...'}
          {cron?.prueba_en && !cron.prueba_hecha && (
            <> Prueba pendiente: {new Date(cron.prueba_en).toLocaleString('es-VE', { timeZone: ZONA })} (VE).</>
          )}
          {cron?.prueba_en && cron.prueba_hecha && <> Prueba ya disparada.</>}
        </span>
        <button className="crm-btn" onClick={abrirEdicionCron}>Editar cron</button>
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

      {editandoCron && cronForm && (
        <div className="ig-modal" onClick={() => setEditandoCron(false)}>
          <div className="ig-modal__box" onClick={e => e.stopPropagation()}>
            <div className="ig-modal__head">
              <h3>Editar cron de Instagram</h3>
              <button className="crm-btn" onClick={() => setEditandoCron(false)}>Cerrar</button>
            </div>
            <div className="ig-modal__body ig-cron-modal__body">
              <p className="ig-cron-advice">
                Recomendado para no arriesgar la cuenta: 1 publicacion automatica al dia mientras la cuenta es
                nueva; como mucho 2 (manana y noche) si ya tiene historial sano. Nunca mas de 3 en total ni en
                rafaga — el sistema no deja guardar mas de 3 al dia (horarios x cantidad). Los horarios de mas
                enganche en Venezuela suelen ser 12:00-14:00 (almuerzo) y 19:00-21:00 (noche).
              </p>

              <div className="ig-cron-field ig-cron-toggle">
                <input
                  id="ig-cron-activo" type="checkbox" checked={cronForm.activo}
                  onChange={e => setCronForm(f => ({ ...f, activo: e.target.checked }))}
                />
                <label htmlFor="ig-cron-activo" style={{ margin: 0 }}>Cron activo</label>
              </div>

              <div className="ig-cron-field">
                <label>Horarios (hora de Venezuela)</label>
                <div className="ig-cron-horarios">
                  {cronForm.horarios.map((h, i) => (
                    <span key={i} style={{ display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
                      <input type="time" value={h} onChange={e => cambiarHorario(i, e.target.value)} />
                      <button type="button" onClick={() => quitarHorario(i)} title="Quitar">✕</button>
                    </span>
                  ))}
                  <button type="button" className="crm-btn" onClick={anadirHorario}>+ Horario</button>
                </div>
              </div>

              <div className="ig-cron-field">
                <label>Publicaciones por disparo</label>
                <select
                  value={cronForm.cantidad}
                  onChange={e => setCronForm(f => ({ ...f, cantidad: e.target.value }))}
                >
                  {[1, 2, 3].map(n => <option key={n} value={n}>{n}</option>)}
                </select>
                <p className="hint">Total al dia con esta config: {cronForm.horarios.length * cronForm.cantidad} publicacion(es).</p>
              </div>

              <div className="ig-cron-field">
                <label>Disparo de prueba (una sola vez, hora de Venezuela)</label>
                <input
                  type="datetime-local" value={cronForm.prueba_en}
                  onChange={e => setCronForm(f => ({ ...f, prueba_en: e.target.value }))}
                />
                <p className="hint">
                  Publica de verdad (no es un simulacro) el siguiente producto pendiente apenas llegue esa hora.
                  Sirve para comprobar que el cron funciona. Dejalo vacio para no programar ninguna prueba.
                </p>
              </div>

              {cronRuns.length > 0 && (
                <div className="ig-cron-field">
                  <label>Ultimos disparos automaticos</label>
                  {cronRuns.map((r, i) => (
                    <p key={i} className="hint">
                      {r.fecha} {r.hora} ({r.tipo}) — {r.resultado?.error
                        ? `error: ${r.resultado.error}`
                        : `${r.resultado?.publicados?.length ?? 0} publicado(s)`}
                    </p>
                  ))}
                </div>
              )}

              {cronError && <p className="ig-msg err">{cronError}</p>}

              <div style={{ display: 'flex', gap: '0.6rem' }}>
                <button className="crm-btn crm-btn--primary" onClick={guardarCron} disabled={guardandoCron}>
                  {guardandoCron ? 'Guardando...' : 'Guardar'}
                </button>
                <button className="crm-btn" onClick={() => setEditandoCron(false)} disabled={guardandoCron}>Cancelar</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
