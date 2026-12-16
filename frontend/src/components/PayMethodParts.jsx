/**
 * Piezas compartidas entre /pago (checkout) y /metodos-de-pago (pagina
 * publica): iconos de cada metodo y el boton de copiar.
 */
import { useState } from 'react'

// Icono junto al titulo de cada metodo. Efectivo va solo con texto, sin icono.
export const ICONOS = {
  binance: { src: '/pay-icons/binance.webp' },
  // El logo de PayPal ya lleva el nombre: el texto queda solo para lectores de pantalla
  paypal: { src: '/pay-icons/paypal.webp', ancho: true, soloLogo: true },
  pago_movil: { src: '/pay-icons/venezuela.webp', ancho: true, insignia: true },
}

export function PayIcon({ id }) {
  const icono = ICONOS[id]
  if (!icono) return null
  return (
    <img
      className={`pay-icon${icono.ancho ? ' pay-icon--wide' : ''}${icono.insignia ? ' pay-icon--insignia' : ''}`}
      src={icono.src}
      alt=""
      loading="lazy"
    />
  )
}

// El navegador de Instagram (y algunos Safari viejos) no siempre deja usar
// navigator.clipboard: ahi se copia con el truco del textarea.
export async function copiarTexto(texto) {
  try {
    await navigator.clipboard.writeText(texto)
    return true
  } catch {
    const area = document.createElement('textarea')
    area.value = texto
    area.setAttribute('readonly', '')
    area.style.position = 'fixed'
    area.style.opacity = '0'
    document.body.appendChild(area)
    area.select()
    let ok = false
    try {
      ok = document.execCommand('copy')
    } catch {
      ok = false
    }
    document.body.removeChild(area)
    return ok
  }
}

export function Copiar({ valor, texto = 'Copiar', className = 'copy' }) {
  const [estado, setEstado] = useState('')
  if (!valor) return null
  return (
    <button
      className={className}
      type="button"
      onClick={async () => {
        const ok = await copiarTexto(valor)
        setEstado(ok ? 'Copiado' : 'No se pudo')
        setTimeout(() => setEstado(''), 1600)
      }}
    >
      {estado || texto}
    </button>
  )
}
