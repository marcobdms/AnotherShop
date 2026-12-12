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

// Llama estilo "clay" (plastilina) de 3 capas, con la base en "dedos" y un
// par de chispas sueltas — inspirada en el look 3D que pidio el usuario,
// dibujada desde cero (no es la imagen de stock que mando de referencia).
function FireIcon() {
  return (
    <svg viewBox="0 0 64 70" aria-hidden="true">
      <defs>
        <linearGradient id="fire-outer" x1="20" y1="8" x2="40" y2="58" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FFB23D" />
          <stop offset="0.45" stopColor="#FF6A2A" />
          <stop offset="1" stopColor="#E23A12" />
        </linearGradient>
        <linearGradient id="fire-middle" x1="22" y1="22" x2="38" y2="58" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FFC94D" />
          <stop offset="1" stopColor="#FF7A1F" />
        </linearGradient>
        <linearGradient id="fire-inner" x1="26" y1="36" x2="34" y2="58" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FFF2A8" />
          <stop offset="1" stopColor="#FFC63D" />
        </linearGradient>
        <radialGradient id="fire-shine" cx="0.35" cy="0.3" r="0.6">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.65" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
        <filter id="fire-shadow" x="-60%" y="-60%" width="220%" height="220%">
          <feDropShadow dx="0" dy="1.5" stdDeviation="2" floodColor="#B9360F" floodOpacity="0.3" />
        </filter>
      </defs>
      <g filter="url(#fire-shadow)">
        <path d="M52,8 C48.7,12.2 49.9,15.5 51.7,16.7 C52.3,14.9 54.7,14.3 52.9,11.9 C52.6,10.4 52.3,8.9 52,8 Z" fill="url(#fire-outer)" />
        <path d="M11,27.8 C8.69,30.74 9.53,33.05 10.79,33.89 C11.21,32.63 12.89,32.21 11.63,30.53 C11.42,29.48 11.21,28.43 11,27.8 Z" fill="url(#fire-outer)" />
        <path
          d="M21,8 C11.12,19 17.7,25.5 19,35 C21.08,44 15.88,53 19.78,57.04 Q23.64,61.2 27.49,57.04 Q31.35,62.16 35.21,57.04 Q39.06,61.2 42.92,57.04 C43.7,46 46.04,35 36.16,26 C39.28,17 23.6,16 21,8 Z"
          fill="url(#fire-outer)"
        />
        <path
          d="M25.85,22.5 C19.13,30.42 23.28,35.1 24.16,41.94 C25.57,48.42 22.04,54.9 24.69,57.73 Q28.62,61.06 32.56,57.73 Q36.49,61.83 40.43,57.73 C40.96,49.86 42.55,41.94 35.83,35.46 C37.95,28.98 27.62,28.26 25.85,22.5 Z"
          fill="url(#fire-middle)"
        />
        <path
          d="M29.65,36 C25.5,41.06 27.49,44.05 28.04,48.42 C28.91,52.56 26.73,56.7 28.37,58.42 Q30.8,60.92 33.23,58.42 Q35.66,61.5 38.09,58.42 C38.41,53.48 39.4,48.42 35.25,44.28 C36.56,40.14 30.74,39.68 29.65,36 Z"
          fill="url(#fire-inner)"
        />
      </g>
      <ellipse cx="23" cy="20" rx="5.5" ry="8.5" fill="url(#fire-shine)" transform="rotate(-18 23 20)" />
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
          <span className="product-card__fire" tabIndex={0} aria-label="Esta prenda se esta vendiendo">
            <FireIcon />
            <span className="product-card__fire-tip" aria-hidden="true">Esta prenda se está vendiendo</span>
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
        {producto.disponible && producto.trending && (
          <p className="product-card__trending-label">Se está vendiendo</p>
        )}
        {producto.disponible
          ? <p className="product-card__price">{formatPrice(producto.precio)}</p>
          : <p className="product-card__unavailable">No disponible</p>
        }
      </div>
    </article>
  )
}
