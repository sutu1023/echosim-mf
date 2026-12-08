import { api, type Role, type User } from './api'
import { authorizationMessage } from './authorizationMessage'
import { apiOrigin, clearSession, keepSession, tabSession, workspaceRoot } from './pagesRuntime'

export type Intent = Role | 'session'

function encoded(bytes: Uint8Array) {
  return btoa(String.fromCharCode(...bytes)).replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '')
}

export function openAuthorization(intent: Intent) {
  // Open directly from the user's click, before Web Crypto yields to the event loop.
  const opened = window.open(apiOrigin + '/auth/workspace', '_blank', 'popup,width=550,height=740')
  if (!opened) throw new Error('授权窗口未能打开。请允许此网站打开弹窗后重试。')

  const popup: Window = opened

  let cancel!: () => void
  const result = new Promise<User>((resolve, reject) => {
    const state = encoded(crypto.getRandomValues(new Uint8Array(32)))
    const verifier = encoded(crypto.getRandomValues(new Uint8Array(32)))
    let finished = false
    let redeeming = false
    let issued = ''

    function finish() {
      finished = true
      window.removeEventListener('message', receive)
      window.clearInterval(closedTimer)
      window.clearTimeout(deadline)
      if (!popup.closed) popup.close()
    }
    function fail(cause: unknown) {
      if (finished) return
      finish()
      if (issued && issued === tabSession()?.token) clearSession()
      reject(cause)
    }
    async function receive(event: MessageEvent) {
      if (finished || redeeming) return
      const data = authorizationMessage(event, popup, apiOrigin, state)
      if (!data) return
      try {
        if (data.type === 'ready') {
          const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier))
          if (!finished) popup.postMessage({
            type: 'echosim:authorize', redirect_uri: workspaceRoot, intent,
            state, code_challenge: encoded(new Uint8Array(digest)),
          }, apiOrigin)
          return
        }
        if (data.type === 'cancel') { cancel(); return }
        if (data.type !== 'authorized') return
        redeeming = true
        popup.postMessage({ type: 'echosim:received', state }, apiOrigin)
        const grant = await api<{ access_token: string }>('/auth/workspace/token', {
          method: 'POST', body: { redirect_uri: workspaceRoot, state, code: data.code, code_verifier: verifier },
        })
        if (finished) return
        issued = grant.access_token
        keepSession(issued)
        const user = await api<User>('/auth/me')
        if (finished) return
        finish()
        resolve(user)
      } catch (cause) { fail(cause) }
    }
    cancel = () => fail(new Error('授权已取消，可以重新登录。'))
    window.addEventListener('message', receive)
    const closedTimer = window.setInterval(() => {
      if (!redeeming && popup.closed) cancel()
    }, 350)
    const deadline = window.setTimeout(() => fail(new Error('授权等待已超时，请重试。')), 5 * 60 * 1000)
  })
  return { result, cancel }
}
