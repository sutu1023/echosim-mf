type Message = { type: 'ready' | 'cancel' } | { type: 'authorized'; code: string }

export function authorizationMessage(
  event: Pick<MessageEvent, 'origin' | 'source' | 'data'>,
  popup: Window, origin: string, state: string,
): Message | null {
  if (event.source !== popup || event.origin !== origin) return null
  const data = event.data
  if (data?.type === 'echosim:ready') return { type: 'ready' }
  if (data?.state !== state) return null
  if (data.type === 'echosim:cancel') return { type: 'cancel' }
  if (data.type === 'echosim:authorized' && typeof data.code === 'string' &&
      /^[A-Za-z0-9_-]{43}$/.test(data.code)) return { type: 'authorized', code: data.code }
  return null
}
