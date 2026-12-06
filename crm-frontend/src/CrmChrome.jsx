import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { loginAdmin } from './api/catalog'
import { ADMIN_SESSION_EXPIRED, clearAdminSession, getAdminUser } from './utils/adminSession'

export function useCrmSession() {
  const [usuario, setUsuario] = useState(() => getAdminUser())

  // El backend devolvio 401: la sesion caduco o se cerro en otro sitio.
  useEffect(() => {
    const onExpired = () => setUsuario(null)
    window.addEventListener(ADMIN_SESSION_EXPIRED, onExpired)
    return () => window.removeEventListener(ADMIN_SESSION_EXPIRED, onExpired)
  }, [])

  // loginAdmin ya guardo la sesion; aqui solo se refleja en el estado.
  function login(username) {
    setUsuario(username)
  }

  function logout() {
    clearAdminSession()
    setUsuario(null)
  }

  return { usuario, login, logout }
}

export function CrmLogin({ onAuth }) {
  const [pwd, setPwd] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit() {
    if (!pwd) return
    setLoading(true)
    setError('')
    try {
      onAuth(await loginAdmin(pwd))
    } catch (err) {
      setPwd('')
      const message = err instanceof Error ? err.message : ''
      setError(message && message !== 'Failed to fetch' ? message : 'Error de conexion. Intentalo de nuevo.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="crm-page crm-login">
      <div className="crm-login__form">
        <p className="crm-brand">Another NPC Shop CRM</p>
        <input
          className="crm-input"
          type="password"
          placeholder="Contrasena admin"
          value={pwd}
          onChange={event => {
            setPwd(event.target.value)
            setError('')
          }}
          onKeyDown={event => event.key === 'Enter' && handleSubmit()}
          autoFocus
        />
        <button
          className="crm-btn crm-btn--primary"
          onClick={handleSubmit}
          disabled={!pwd || loading}
        >
          {loading ? 'Entrando...' : 'Entrar'}
        </button>
        {error && <p className="crm-debt bad">{error}</p>}
      </div>
    </div>
  )
}

export function CrmHeader({ onLogout, extra }) {
  return (
    <header className="crm-header">
      <span className="crm-brand">Another NPC Shop CRM</span>
      <nav className="crm-nav" aria-label="Navegacion CRM">
        <NavLink
          to="/dashboard"
          className={({ isActive }) => `crm-nav-link${isActive ? ' active' : ''}`}
        >
          Dashboard
        </NavLink>
        <NavLink
          to="/clientes"
          className={({ isActive }) => `crm-nav-link${isActive ? ' active' : ''}`}
        >
          Clientes
        </NavLink>
        <NavLink
          to="/pedidos"
          className={({ isActive }) => `crm-nav-link${isActive ? ' active' : ''}`}
        >
          Pedidos
        </NavLink>
        <NavLink
          to="/import"
          className={({ isActive }) => `crm-nav-link${isActive ? ' active' : ''}`}
        >
          Importar
        </NavLink>
        <NavLink
          to="/admin"
          className={({ isActive }) => `crm-nav-link${isActive ? ' active' : ''}`}
        >
          Admin
        </NavLink>
        <NavLink
          to="/instagram"
          className={({ isActive }) => `crm-nav-link${isActive ? ' active' : ''}`}
        >
          Instagram
        </NavLink>
        <NavLink
          to="/ajustes"
          className={({ isActive }) => `crm-nav-link${isActive ? ' active' : ''}`}
        >
          Ajustes
        </NavLink>
        {extra && extra}
        <button className="crm-btn" onClick={onLogout}>Salir</button>
      </nav>
    </header>
  )
}

export function CrmSkeleton({ rows = 10, variant = 'page' }) {
  return (
    <div className={`crm-skeleton crm-skeleton--${variant}`} aria-busy="true">
      {Array.from({ length: rows }).map((_, index) => (
        <span key={index} className="crm-skeleton__line" />
      ))}
    </div>
  )
}

export function CrmSpinner({ label = 'Cargando' }) {
  return (
    <div className="crm-spinner-wrap" role="status" aria-live="polite">
      <span className="crm-spinner" aria-hidden="true" />
      <span className="crm-spinner-label">{label}</span>
    </div>
  )
}
