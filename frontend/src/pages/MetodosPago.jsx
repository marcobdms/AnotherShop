/**
 * MetodosPago.jsx — pagina publica con los datos de pago, para quien compra
 * por WhatsApp o Instagram y solo necesita copiar los datos.
 *
 * Reutiliza el aspecto de /pago (mismas tarjetas .pay-option) pero sin pedido:
 * no hay importe ni formulario, solo datos para copiar, QR y enlace.
 * Zelle no se muestra mientras no tenga datos reales.
 */
import { useEffect, useState } from 'react'
import { fetchPaymentMethods } from '../api/catalog'
import Footer from '../components/Footer'
import { Copiar, ICONOS, PayIcon } from '../components/PayMethodParts'
import './Checkout.css'

// Las instrucciones del checkout hablan del numero de pedido; aqui no hay pedido.
const INSTRUCCIONES = {
  binance: 'Desde tu app de Binance: Pay → Enviar, al Pay ID o al email. Es instantáneo y sin comisión.',
  pago_movil: 'Escanea el QR interbancario desde tu banco o haz el Pago Móvil con estos datos.',
  paypal: 'Escanea el QR o abre el enlace. Elige pago de bienes y servicios.',
  efectivo: 'Pagas en dólares en efectivo, en persona, al recibir la prenda. Te escribimos para acordar dónde y cuándo.',
}

const formatTasa = (value) =>
  Number(value).toLocaleString('es-VE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

function MetodosSkeleton() {
  return (
    <main className="checkout-page checkout-page--narrow">
      <div className="pay-skeleton__title" />
      <div className="pay-skeleton__sub" />
      <ul className="pay-list">
        {Array.from({ length: 4 }, (_, i) => (
          <li key={i} className="pay-option pay-skeleton__option">
            <div className="pay-skeleton__row">
              <span className="pay-skeleton__icon" />
              <span className="pay-skeleton__label" />
            </div>
          </li>
        ))}
      </ul>
    </main>
  )
}

export default function MetodosPago() {
  const [config, setConfig] = useState({ tasa_bs: 0, metodos: [] })
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [abierto, setAbierto] = useState(null)

  useEffect(() => {
    fetchPaymentMethods()
      .then(data => {
        setConfig(data)
        const primero = (data.metodos || []).find(m => m.activo !== false)
        setAbierto(primero?.id ?? null)
      })
      .catch(err => setError(err.message))
      .finally(() => setCargando(false))
  }, [])

  // Mismo criterio que /pago: no revelar la lista hasta tener los iconos,
  // para que no aparezca a trozos.
  const [iconsReady, setIconsReady] = useState(false)
  useEffect(() => {
    if (cargando) return undefined
    let cancelado = false
    const urls = config.metodos.filter(m => ICONOS[m.id]).map(m => ICONOS[m.id].src)
    Promise.allSettled(urls.map(src => new Promise(resolve => {
      const img = new Image()
      img.onload = resolve
      img.onerror = resolve
      img.src = src
    }))).then(() => { if (!cancelado) setIconsReady(true) })
    return () => { cancelado = true }
  }, [cargando, config.metodos])

  if (cargando || !iconsReady) return <MetodosSkeleton />

  const metodos = config.metodos.filter(m => m.activo !== false)
  const tasa = Number(config.tasa_bs) || 0

  return (
    <>
      <main className="checkout-page checkout-page--narrow pay-methods-page">
        <h1 className="checkout-title">Métodos de pago</h1>
        <p className="checkout-sub">Toca un método para ver sus datos. Cada dato se copia con un toque.</p>

        {error && <p className="pay-empty">No se pudieron cargar los métodos de pago. Inténtalo de nuevo en un momento.</p>}

        <ul className="pay-list">
          {metodos.map(m => {
            const activo = abierto === m.id
            const datos = (m.datos || []).filter(d => d.valor)
            const todo = datos.map(d => `${d.label}: ${d.valor}`).join('\n')
            // El enlace del checkout lleva el importe; aqui se abre sin importe.
            const enlace = m.enlace ? m.enlace.replace(/\{monto\}\w*/, '') : ''
            return (
              <li key={m.id} className={`pay-option${activo ? ' pay-option--active' : ''}`}>
                <button
                  className="pay-option__head"
                  onClick={() => setAbierto(activo ? null : m.id)}
                  aria-expanded={activo}
                  type="button"
                >
                  <span className="pay-option__title">
                    <PayIcon id={m.id} />
                    <span className={ICONOS[m.id]?.soloLogo ? 'sr-only' : undefined}>{m.titulo || m.id}</span>
                  </span>
                  {m.etiqueta && <span className="pay-badge">{m.etiqueta}</span>}
                  <span className="pay-methods__chevron" aria-hidden="true" />
                </button>

                {activo && (
                  <div className="pay-option__body">
                    <p className="pay-instructions">{INSTRUCCIONES[m.id] || m.instrucciones}</p>

                    {m.qr && (
                      <figure className="pay-qr">
                        <img src={m.qr} alt={`QR de ${m.titulo || m.id}`} />
                        <figcaption>
                          Escanea desde tu app ·{' '}
                          <a href={m.qr} download={`qr-${m.id}.png`}>Guardar QR</a>
                        </figcaption>
                      </figure>
                    )}

                    {enlace && (
                      <a className="btn btn--ghost pay-link" href={enlace} target="_blank" rel="noopener noreferrer">
                        Abrir {m.titulo || m.id}
                      </a>
                    )}

                    {datos.map(d => (
                      <div className="pay-data" key={d.label}>
                        <span className="pay-data__label">{d.label}</span>
                        <span className="pay-data__value">{d.valor}</span>
                        <Copiar valor={d.valor} />
                      </div>
                    ))}

                    {m.id === 'pago_movil' && tasa > 0 && (
                      <p className="pay-hint">Tasa BCV de hoy: {formatTasa(tasa)} Bs por dólar.</p>
                    )}

                    {datos.length > 1 && (
                      <Copiar valor={todo} texto="Copiar todos los datos" className="btn btn--ghost pay-link pay-methods__copy-all" />
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      </main>
      <Footer />
    </>
  )
}
