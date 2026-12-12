/**
 * ProductCard.jsx
 * Desktop: hover sobre la tarjeta muestra la segunda imagen.
 * Mobile:  swipe táctil cambia entre imágenes.
 * Sin flechas visibles — interacción implícita.
 */
import { useExitNavigate } from '../hooks/useExitNavigate'
import { useState, useRef, useCallback, useEffect } from 'react'
import { formatPrice } from '../api/catalog'
import { getProductBrandLabel } from '../utils/brand'

function HeartIcon({ filled }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24"
      fill={filled ? 'currentColor' : 'none'}
      stroke="currentColor" strokeWidth="1.5"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z" />
    </svg>
  )
}

// Llama estilo "clay" (plastilina), no emoji: dos lenguas asimetricas con
// quiebre (flicker) para que se lea como fuego y no como una gota/diamante.
function FireIcon() {
  return (
    <svg viewBox="0 0 48 48" aria-hidden="true">
      <defs>
        <linearGradient id="fire-outer" x1="24" y1="6" x2="24" y2="41" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FF8A3D" />
          <stop offset="0.55" stopColor="#FF5B28" />
          <stop offset="1" stopColor="#D93214" />
        </linearGradient>
        <linearGradient id="fire-inner" x1="24" y1="15" x2="24" y2="41" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FFE17A" />
          <stop offset="1" stopColor="#FF9A3D" />
        </linearGradient>
        <radialGradient id="fire-shine" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.5" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
        <filter id="fire-shadow" x="-50%" y="-50%" width="200%" height="200%">
          <feDropShadow dx="0" dy="1.2" stdDeviation="1.4" floodColor="#B9360F" floodOpacity="0.35" />
        </filter>
      </defs>
      <g filter="url(#fire-shadow)">
        <path
          d="M24,41 C12.45,28.46 11.9,17.9 22.35,13.94 C23.45,10.64 21.69,9.98 22.79,8 C24.77,11.3 29.5,15.26 31.7,21.2 C35.55,30.44 33.35,39.02 24,41 Z"
          fill="url(#fire-outer)"
        />
        <path
          d="M25.5,41 C16.58,32.26 17.43,24.9 24.23,22.14 C25.08,19.84 26.05,19.38 26.9,18 C28.43,20.3 29.75,23.06 31.45,27.2 C34.42,33.64 32.73,39.62 25.5,41 Z"
          fill="url(#fire-inner)"
        />
      </g>
      <ellipse cx="19" cy="20" rx="3.4" ry="4.6" fill="url(#fire-shine)" transform="rotate(-20 19 20)" />
    </svg>
  )
}

export default function ProductCard({ producto, isFavorite = false, onFavoriteClick }) {
  const navigate = useExitNavigate()
  const images = producto.imagenes?.length > 0 ? producto.imagenes : [producto.imagen]
  const hasMultiple = images.length > 1
  const carouselRef = useRef(null)
  const brandLabel = getProductBrandLabel(producto)
  const swatches = producto.variante_hex
    ? [{ hex: producto.variante_hex, label: producto.variante_color || 'Color' }]
    : []

  // displayIndex controla qué imagen se muestra
  // Desktop: hover → 1, blur → 0
  // Mobile:  swipe → incrementa / decrementa
  const [displayIndex, setDisplayIndex] = useState(0)
  // 'add' | 'remove' mientras dura la animación del corazón (solo escritorio)
  const [heartPop, setHeartPop] = useState(null)
  const touchStartX = useRef(null)
  const isDragging = useRef(false)

  // Misma clave que usa Catalog.jsx para el key={} del grid: identifica la
  // card exacta (variantes de color comparten id de producto).
  const productKey = producto.variante_color ? `${producto.id}-${producto.variante_color}` : producto.id

  function handleClick() {
    if (!isDragging.current) {
      // Guarda la card exacta (y el scroll como respaldo) para volver
      // centrado en ella, no solo a la misma posicion Y de antes.
      sessionStorage.setItem('catalog-scroll', JSON.stringify({ key: productKey, y: window.scrollY }))
      navigate(`/producto/${producto.id}`)
    }
  }

  function handleFavorite(e) {
    e.stopPropagation()
    setHeartPop(isFavorite ? 'remove' : 'add')
    if (onFavoriteClick) onFavoriteClick(producto)
  }

  // ── Desktop hover ───────────────────────────────────────────────────────────
  const handleMouseEnter = useCallback(() => {
    if (hasMultiple) setDisplayIndex(1)
  }, [hasMultiple])

  const handleMouseLeave = useCallback(() => {
    setDisplayIndex(0)
  }, [])

  // ── Mobile swipe ────────────────────────────────────────────────────────────
  useEffect(() => {
    const el = carouselRef.current
    if (!el) return

    const handleTouchStart = (e) => {
      touchStartX.current = e.touches[0].clientX
      isDragging.current = false
    }

    const handleTouchMove = (e) => {
      if (touchStartX.current === null) return
      const diff = e.touches[0].clientX - touchStartX.current
      if (Math.abs(diff) > 8) {
        isDragging.current = true
        e.preventDefault()
      }
    }

    const handleTouchEnd = (e) => {
      if (touchStartX.current === null) return
      const diff = touchStartX.current - e.changedTouches[0].clientX
      if (Math.abs(diff) > 40 && hasMultiple) {
        if (diff > 0) {
          setDisplayIndex(i => Math.min(i + 1, images.length - 1))
        } else {
          setDisplayIndex(i => Math.max(i - 1, 0))
        }
      }
      touchStartX.current = null
    }

    el.addEventListener('touchstart', handleTouchStart, { passive: true })
    el.addEventListener('touchmove', handleTouchMove, { passive: false })
    el.addEventListener('touchend', handleTouchEnd, { passive: true })

    return () => {
      el.removeEventListener('touchstart', handleTouchStart)
      el.removeEventListener('touchmove', handleTouchMove)
      el.removeEventListener('touchend', handleTouchEnd)
    }
  }, [hasMultiple, images.length])

  return (
    <article
      className="product-card"
      data-product-key={productKey}
      onClick={handleClick}
      onKeyDown={e => e.key === 'Enter' && handleClick()}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      role="link"
      tabIndex={0}
      aria-label={`Ver ${producto.nombre}`}
    >
      <div 
        ref={carouselRef}
        className={`product-card__img-wrap ${!producto.disponible ? 'sold-out' : ''}`}
      >
        {/* Carrusel: una sola imagen montada (key=displayIndex fuerza un
            remount real). Antes eran todas las fotos apiladas con opacity,
            y en iOS/WebKit un swipe rapido de ida y vuelta podia dejar
            pintada la capa vieja aunque el dot activo ya hubiera cambiado.
            Con un solo <img> no hay capa vieja que arrastrar. */}
        <div className="product-card__carousel">
          <img
            key={displayIndex}
            src={images[displayIndex]}
            alt={`${producto.nombre} ${displayIndex + 1}`}
            loading="lazy"
            className="product-card__carousel-img"
            onError={e => { e.target.style.visibility = 'hidden' }}
          />
          {/* Precarga silenciosa del resto: nunca se muestran, solo calientan
              la cache para que el swipe/hover siguiente sea instantaneo. */}
          {hasMultiple && (
            <div className="product-card__carousel-preload" aria-hidden="true">
              {images.map((src, i) => i !== displayIndex && <img key={i} src={src} alt="" loading="lazy" />)}
            </div>
          )}
        </div>

        {!producto.disponible && <div className="sold-out-overlay">Agotado</div>}
        {!producto.disponible && <span className="product-card__badge">Agotado</span>}
        {producto.disponible && producto.trending && (
          <span className="product-card__fire" aria-label="Se esta vendiendo">
            <FireIcon />
          </span>
        )}

        {/* Dots — solo en mobile (si hay múltiples imágenes) */}
        {hasMultiple && (
          <div className="product-card__dots product-card__dots--mobile">
            {images.map((_, i) => (
              <span
                key={i}
                className={`product-card__dot ${i === displayIndex ? 'product-card__dot--active' : ''}`}
              />
            ))}
          </div>
        )}

        {/* Favorito */}
        {producto.disponible && (
          <button
            className={`product-card__fav ${isFavorite ? 'product-card__fav--active' : ''}${heartPop ? ` product-card__fav--pop-${heartPop}` : ''}`}
            onClick={handleFavorite}
            onAnimationEnd={() => setHeartPop(null)}
            aria-label={isFavorite ? 'Quitar de favoritos' : 'Añadir a favoritos'}
          >
            <HeartIcon filled={isFavorite} />
          </button>
        )}
      </div>

      <div className="product-card__info">
        <div className="product-card__title-row">
          <p className="product-card__name">{producto.nombre}</p>
          {swatches.length > 0 && (
            <div className="product-card__swatches" aria-label="Colores disponibles">
              {swatches.map(swatch => (
                <span
                  key={`${swatch.hex}-${swatch.label}`}
                  className="product-card__swatch"
                  style={{ '--swatch-color': swatch.hex }}
                  title={swatch.label}
                />
              ))}
            </div>
          )}
        </div>
        {brandLabel && (
          <p className="product-card__brand">{brandLabel}</p>
        )}
        {producto.disponible
          ? <p className="product-card__price">{formatPrice(producto.precio)}</p>
          : <p className="product-card__unavailable">No disponible</p>
        }
      </div>
    </article>
  )
}
