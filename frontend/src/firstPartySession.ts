import { api, type Role, type User } from './api'

export function bindVisitor() {
  const bind = () => api('/auth/demo/visitor', { method: 'POST' })
  return navigator.locks ? navigator.locks.request('echosim-demo-visitor', bind) : bind()
}

export async function signIntoDemo(role: Role) {
  await bindVisitor()
  const login = () => api<{ user: User; project_id: string; run_id: string }>('/auth/demo', {
    method: 'POST', body: { role },
  })
  return navigator.locks ? navigator.locks.request('echosim-demo-login', login) : login()
}
