/**
 * LandingCarousel — vista previa aleatoria del catalogo sobre el segundo video.
 * Reutiliza los estilos del carrusel de producto (product-carousel*).
 * Cada visita muestra unos cuantos productos disponibles al azar; pulsar uno
 * lleva a su pagina.
 */
import { useMemo, useRef, useState } from 'react'
import { useCatalog } from '../hooks/useCatalog'
import { useExitNavigate, isPlainClick } from '../hooks/useExitNavigate'
import { formatPrice } from '../api/catalog'

const MAX_ITEMS = 8

function shuffle(list) {
  const copy = [...list]
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[copy[i], copy[j]] = [copy[j], copy[i]]
  }
  return copy
}

export default function LandingCarousel() {
  const { catalog } = useCatalog()
  const navigate = useExitNavigate()
  const [index, setIndex] = useState(0)
  const touchStartX = useRef(null)
  const swiped = useRef(false)

  // Un producto por id (el catalogo repite el id por cada color).
  const items = useMemo(() => {
    const seen = new Set()
    const available = []
    for (const p of catalog?.productos ?? []) {
      if (!p.disponible || !p.imagen || seen.has(p.id)) continue
      seen.add(p.id)
      available.push(p)
    }
    return shuffle(available).slice(0, MAX_ITEMS)
  }, [catalog])

  if (items.length === 0) return null

  const total = items.length
  const current = items[index]
  const prev = () => setIndex(i => (i - 1 + total) % total)
  const next = () => setIndex(i => (i + 1) % total)
  const href = `/producto/${current.id}`

  return (
    <div
      className="product-carousel landing-carousel"
      onTouchStart={e => {
        touchStartX.current = e.touches[0].clientX
        swiped.current = false
      }}
      onTouchEnd={e => {
        if (touchStartX.current === null) return
        const dx = e.changedTouches[0].clientX - touchStartX.current
        touchStartX.current = null
        if (Math.abs(dx) > 40) {
          swiped.current = true
          dx < 0 ? next() : prev()
        }
      }}
    >
      <a
        href={href}
        className="landing-carousel__link"
        onClick={event => {
          if (swiped.current) {
            event.preventDefault()
            return
          }
          if (!isPlainClick(event)) return
          event.preventDefault()
          navigate(href)
        }}
      >
        <img
          key={current.id}
          className="product-carousel__img"
          src={current.imagen}
          alt={current.nombre}
          draggable="false"
          onError={e => { e.target.style.visibility = 'hidden' }}
        />
        <span className="landing-carousel__caption">
          <span className="landing-carousel__name">{current.nombre.toLowerCase()}</span>
          <span className="landing-carousel__price">{formatPrice(current.precio)}</span>
        </span>
      </a>

      {/* Precarga silenciosa del resto para que el cambio sea instantaneo */}
      <div className="product-carousel__preload" aria-hidden="true">
        {items.map((p, i) => i !== index && <img key={p.id} src={p.imagen} alt="" loading="lazy" />)}
      </div>

      {total > 1 && (
        <>
          <button className="product-carousel__btn product-carousel__btn--prev" onClick={prev} aria-label="Anterior">
            &#8592;
          </button>
          <button className="product-carousel__btn product-carousel__btn--next" onClick={next} aria-label="Siguiente">
            &#8594;
          </button>
          <div className="product-carousel__dots">
            {items.map((p, i) => (
              <button
                key={p.id}
                className={`product-carousel__dot ${i === index ? 'product-carousel__dot--active' : ''}`}
                onClick={() => setIndex(i)}
                aria-label={`Producto ${i + 1}`}
              />
            ))}
          </div>
        </>
      )}
    </div>
  )
}
