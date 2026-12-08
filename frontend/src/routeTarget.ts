export const stages = ['evidence', 'graph', 'cast', 'run', 'analysis', 'dialogue'] as const
export type StageName = typeof stages[number]
export type Target = { projectId: string; runId: string; stage: StageName }
export const home: Target = { projectId: '', runId: '', stage: 'evidence' }
export function fromFragment(hash: string): Target | null {
  const match = /^#\/projects\/([a-zA-Z0-9_-]+)(?:\/runs\/([a-zA-Z0-9_-]+))?$/.exec(hash)
  return match ? { projectId: match[1], runId: match[2] || '', stage: match[2] ? 'run' : 'evidence' } : null
}
export function shareFragment(project: string, run = '') {
  return '#/projects/' + encodeURIComponent(project) + (run ? '/runs/' + encodeURIComponent(run) : '')
}
export function validTarget(value: unknown): value is Target {
  const t = value as Partial<Target> | null
  if (!t || typeof t.projectId !== 'string' || typeof t.runId !== 'string' ||
      !stages.includes(t.stage as StageName)) return false
  if (!t.projectId) return !t.runId && t.stage === 'evidence'
  return /^[a-zA-Z0-9_-]+$/.test(t.projectId) && (!t.runId || /^[a-zA-Z0-9_-]+$/.test(t.runId))
}
