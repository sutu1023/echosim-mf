import type { Citation, Stage } from './workflow'

export type MaterialRef = Citation & { kind: 'material'; alias?: string }
export type EventRef = {
  kind: 'event'
  alias?: string
  id: string
  ordinal: number
  round: number
  platform: string
  category: string
}
export type Reference = MaterialRef | EventRef
export type Skill = {
  id: string
  name: string
  version: string
  enabled: boolean
}
export type Trace = {
  operation: string
  tool: string
  item_count: number
  result: string
  elapsed_ms: number
  server_version: string
  protocol_version: string
}
export type Section = {
  id: string
  title: string
  text: string
  supported: boolean
  references: Reference[]
}
export type Report = {
  preloaded?: boolean
  title: string
  question: string
  sections: Section[]
  model: string
  skill: Skill
  request_id: string
}
export type ReportStage = Stage<Report> & {
  skill: Skill
  trace: Trace[]
  progress: { phase: string; completed: number; total: number } | null
}
export type AnalysisRun = {
  run_id: string
  rounds: number
  status: string
  created_at: string
}
export const platformName = (platform: string) =>
  platform === 'forum' ? '论坛' : '短帖平台'
