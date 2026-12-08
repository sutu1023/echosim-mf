import { apiOrigin, pagesBuild, tabSession } from './pagesRuntime'

export type Role = 'analyst' | 'reviewer'
export type DemoTokenQuota = { limit: number; used: number; reserved: number; remaining: number }
export type User = {
  id: string
  username: string
  display_name: string
  role: Role
  demo_project_id?: string
  demo_run_id?: string
}
export type Project = {
  id: string
  name: string
  created_at: string
  role: Role
  demo_run_id?: string
  demo_token_quota?: DemoTokenQuota
}

export function roleName(role: Role) {
  return role === 'analyst' ? '分析员' : '只读复核员'
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

type Options = { method?: string; body?: unknown; form?: FormData }

export async function request(path: string, options: Options = {}): Promise<Response> {
  const headers: Record<string, string> = {}
  const token = pagesBuild ? tabSession()?.token : null
  if (token && path !== '/auth/workspace/token') headers.Authorization = 'Bearer ' + token
  let body: BodyInit | undefined
  if (options.form) {
    body = options.form
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.body)
  }
  const projectId = (options.method === 'POST' || options.method === 'PATCH')
    ? /^\/projects\/([^/]+)/.exec(path)?.[1] : undefined
  function notifyWrite(started: boolean) {
    if (projectId) window.dispatchEvent(new CustomEvent('project-write', { detail: { projectId, started } }))
  }
  notifyWrite(true)
  let response: Response
  try {
    response = await fetch(apiOrigin + '/api/v1' + path, {
      method: options.method || 'GET',
      headers,
      body,
      credentials: pagesBuild ? 'omit' : 'same-origin',
    })
  } finally {
    notifyWrite(false)
  }
  if (pagesBuild && token && token !== tabSession()?.token) {
    throw new ApiError(401, '本标签的登录身份已更改。')
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    if (
      response.status === 401 &&
      path !== '/auth/login' &&
      path !== '/auth/me' && path !== '/auth/workspace/token' &&
      (!pagesBuild || (token && token === tabSession()?.token))
    ) {
      window.dispatchEvent(new Event('session-expired'))
    }
    const message =
      payload.detail?.message ||
      (response.status === 422 ? '输入格式不正确。' : '请求暂时未能完成。')
    throw new ApiError(response.status, message)
  }
  return response
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const response = await request(path, options)
  return response.status === 204 ? (undefined as T) : response.json()
}

export async function download(path: string, filename: string) {
  const session = pagesBuild ? tabSession()?.scope : null
  const response = await request(path)
  const file = await response.blob()
  if (pagesBuild && session !== tabSession()?.scope) return
  const link = document.createElement('a')
  const href = URL.createObjectURL(file)
  link.href = href
  link.download = filename
  document.body.append(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(href), 1000)
}

export function messageOf(cause: unknown) {
  return cause instanceof Error ? cause.message : '无法连接服务，请重试。'
}
