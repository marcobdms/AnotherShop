/**
 * Home.jsx — Banner de vídeo a pantalla completa
 * Desktop: vídeo 16:9, texto izquierda abajo, botón ver catálogo
 * Mobile:  vídeo 9:16 (object-position center), texto centrado una palabra por línea
 */
import { useNavigate } from 'react-router-dom'
import { useState, useEffect, useRef } from 'react'
import LandingCarousel from '../components/LandingCarousel'

// En movil (vertical) se sirven versiones 9:16 de los dos videos.
const MOBILE_QUERY = '(max-width: 640px)'

function useIsMobile() {
  const [isMobile, setIsMobile] = useState(
    () => typeof window !== 'undefined' && window.matchMedia(MOBILE_QUERY).matches,
  )
  useEffect(() => {
    const query = window.matchMedia(MOBILE_QUERY)
    const onChange = () => setIsMobile(query.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])
  return isMobile
}

// El segundo video no se descarga hasta acercarse a el, y se pausa al salir de
// pantalla (ahorra datos y CPU: el primero ya carga con la pagina).
function useVideoWhenVisible(videoRef, src) {
  useEffect(() => {
    const video = videoRef.current
    if (!video) return undefined
    // Al cambiar de version (rotar el movil) se descarta la anterior.
    if (video.getAttribute('src') && video.getAttribute('src') !== src) {
      video.removeAttribute('src')
      video.load()
    }
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        if (!video.getAttribute('src')) video.src = src
        video.play().catch(() => {})
      } else {
        video.pause()
      }
    }, { rootMargin: '300px 0px' })
    observer.observe(video)
    return () => observer.disconnect()
  }, [videoRef, src])
}

export default function Home() {
  const navigate = useNavigate()
  const [isFadingOut, setIsFadingOut] = useState(false)
  const [videoReady, setVideoReady] = useState(false)
  const videoRef = useRef(null)
  const video2Ref = useRef(null)
  const isMobile = useIsMobile()
  useVideoWhenVisible(video2Ref, isMobile ? '/another2-m.mp4' : '/another2.mp4')

  // Fallback: si en 2.5s el vídeo no dispara canPlay, mostramos igualmente
  useEffect(() => {
    const timeout = setTimeout(() => setVideoReady(true), 2500)
    return () => clearTimeout(timeout)
  }, [])

  const handleCatalogClick = (e) => {
    e.preventDefault()
    setIsFadingOut(true)
    setTimeout(() => navigate('/catalogo'), 500)
  }

  return (
    <div className={`home-page ${isFadingOut ? 'home-page--fade' : ''}`}>
      {/* Banner: oculto hasta que el vídeo esté listo — todo aparece sincronizado */}
      <section className={`home-banner ${videoReady ? 'home-banner--ready' : ''}`}>
        <video
          ref={videoRef}
          className="home-banner__video"
          src={isMobile ? '/another-m.mp4' : '/another.mp4'}
          autoPlay
          muted
          loop
          playsInline
          preload="auto"
          onCanPlay={() => setVideoReady(true)}
        />

        {/* Overlay oscuro sutil */}
        <div className="home-banner__overlay" />

        {/* Titulo y subtitulo centrados sobre el video (replica el que llevaba incrustado) */}
        <div className="home-banner__heading">
          <h1 className="home-banner__title">
            <span className="home-banner__word">ANOTHER</span>{' '}
            <span className="home-banner__word">NPC</span>{' '}
            <span className="home-banner__word">SHOP</span>
          </h1>
          <p className="home-banner__subtitle">Christmas Collection</p>
        </div>

        {/* Contenido sobre el vídeo */}
        <div className="home-banner__content">
          <a
            href="/catalogo"
            className="home-banner__cta"
            onClick={handleCatalogClick}
          >
            VER CATÁLOGO
          </a>
        </div>
      </section>

      {/* Segunda seccion: replica de la primera con el video 2 y un carrusel del
          catalogo sobre el agua. El escenario mantiene la proporcion del video para
          que el carrusel quede siempre en el mismo sitio. */}
      <section className="home-wall2" aria-label="Vista previa del catálogo">
        <div className="home-wall2__stage">
          <video
            ref={video2Ref}
            className="home-wall2__video"
            muted
            loop
            playsInline
            preload="none"
          />
          <div className="home-wall2__carousel">
            <LandingCarousel />
          </div>
        </div>
      </section>
    </div>
  )
}
