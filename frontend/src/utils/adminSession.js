// Sesion de administrador. El token lo emite el backend tras validar la contrasena
// (POST /admin-auth/login) y caduca; vive solo en sessionStorage de esta pestana.
const TOKEN_KEY = 'admin_session_token'
const USER_KEY = 'admin_auth_user'

export const ADMIN_SESSION_EXPIRED = 'admin:session-expired'

function store() {
  try {
    return window.sessionStorage
  } catch (_) {
    return null
  }
}

export function getAdminToken() {
  return store()?.getItem(TOKEN_KEY) || ''
}

// Sin token no hay sesion, aunque quede un nombre de usuario de una version anterior.
export function getAdminUser() {
  const s = store()
  return s && s.getItem(TOKEN_KEY) ? s.getItem(USER_KEY) : null
}

export function saveAdminSession({ token, usuario }) {
  const s = store()
  if (!s) return
  s.setItem(TOKEN_KEY, token)
  s.setItem(USER_KEY, usuario)
}

export function clearAdminSession({ expired = false } = {}) {
  const s = store()
  s?.removeItem(TOKEN_KEY)
  s?.removeItem(USER_KEY)
  if (expired && typeof window !== 'undefined') {
    window.dispatchEvent(new Event(ADMIN_SESSION_EXPIRED))
  }
}
