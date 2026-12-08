import { shallowRef } from 'vue'
import { pagesBuild, tabSession, workspaceRoot } from './pagesRuntime'
import { fromFragment, home, validTarget, type Target } from './routeTarget'
import type { User } from './api'

export const currentTarget = shallowRef<Target>(home)
export const routeNotice = shallowRef('')
export const incomingShares = shallowRef(0)
let scope = ''
type Entry = { target: Target; scope: string; shared: boolean; invalid: boolean }

function write(target: Target, replace: boolean, shared = false, invalid = false) {
  const data = { echosim: { target, scope, shared, invalid } }
  if (replace) history.replaceState(data, '', workspaceRoot)
  else history.pushState(data, '', workspaceRoot)
  currentTarget.value = target
  routeNotice.value = invalid ? '工作台分享链接格式无效。' : ''
}
function entry(): Entry | null {
  const item = history.state?.echosim
  return item && validTarget(item.target) && typeof item.scope === 'string' ? item : null
}
function readLocation() {
  const incoming = fromFragment(location.hash)
  const saved = entry()
  if (incoming) {
    write(incoming, true, true)
    incomingShares.value++
  } else if (location.hash) write(home, true, !scope, location.hash !== '#/')
  else if (saved && (saved.scope === scope || (saved.shared && !saved.scope))) {
    write(saved.target, true, saved.shared, saved.invalid)
  } else write(home, true)
}
export function startNavigation() {
  // Keep an authenticated entry until /auth/me validates its account. Only an explicit share is unbound.
  const restored = entry()
  if (restored && tabSession()) scope = restored.scope
  readLocation()
  window.addEventListener('popstate', readLocation)
  window.addEventListener('hashchange', readLocation)
}
export function bindNavigation(user: User, newLogin: boolean) {
  if (!pagesBuild) return
  scope = user.id + '/' + (tabSession()?.scope || '')
  const saved = entry()
  if (saved && (saved.scope === scope || (saved.shared && !saved.scope))) {
    write(saved.target, true, saved.shared, saved.invalid)
  } else if (newLogin && user.demo_project_id && user.demo_run_id) {
    write({ projectId: user.demo_project_id, runId: user.demo_run_id, stage: 'run' }, true)
  } else write(home, true)
}
// Only a share still awaiting its authoritative project or run response survives expiry.
export function settleSharedTarget(projectId: string, runId: string) {
  if (!pagesBuild || !scope) return
  const saved = entry()
  if (saved?.shared && saved.scope === scope && saved.target.projectId === projectId && saved.target.runId === runId) {
    write(saved.target, true)
  }
}
export function forgetNavigation(keepShare = false) {
  if (!pagesBuild) return
  const saved = entry()
  scope = ''
  if (keepShare && saved?.shared) write(saved.target, true, true, saved.invalid)
  else write(home, true)
}
export function navigate(target: Target, replace = false) {
  if (!pagesBuild || !validTarget(target)) return
  const current = currentTarget.value
  if (target.projectId === current.projectId && target.runId === current.runId && target.stage === current.stage) {
    if (routeNotice.value) write(target, true)
    return
  }
  write(target, replace)
}
export function follow(event: MouseEvent, target: Target) {
  if (!pagesBuild || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey || event.button !== 0) return
  event.preventDefault()
  navigate(target)
}
