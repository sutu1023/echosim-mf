export const pagesBuild = import.meta.env.MODE === 'pages'
export const apiOrigin = pagesBuild
  ? new URL(import.meta.env.VITE_API_ORIGIN || 'https://123.56.205.2/').origin : ''
export const workspaceRoot = new URL(import.meta.env.BASE_URL, location.origin).href
const key = 'echosim:workspace-session'
type TabSession = { token: string; scope: string }

export function tabSession(): TabSession | null {
  const raw = sessionStorage.getItem(key)
  if (!raw) return null
  try {
    const value = JSON.parse(raw)
    if (typeof value.token === 'string' && typeof value.scope === 'string') return value
  } catch { /* A partially restored tab can authenticate again. */ }
  return null
}
export function keepSession(token: string) {
  sessionStorage.setItem(key, JSON.stringify({ token, scope: crypto.randomUUID() }))
}
export function clearSession() {
  const session = tabSession()
  if (session) {
    const prefix = 'echosim:workspace-launch:' + session.scope + ':'
    for (const name of Object.keys(sessionStorage)) {
      if (name.startsWith(prefix)) sessionStorage.removeItem(name)
    }
  }
  sessionStorage.removeItem(key)
}
