export interface Citation {
  id: string
  document_id: string
  page: number
  filename: string
}
export interface Stage<T> {
  status: 'empty' | 'running' | 'failed' | 'complete'
  attempt: {
    id: string
    status: string
    request_id: string
    error: string | null
  } | null
  version_id: string | null
  model: string | null
  content: T | null
}
export interface GraphSummary {
  text: string
  method: 'model' | 'extractive'
  source_ids: string[]
}
export interface GraphNode {
  id: string
  label: string
  kind: string
  source: Citation
  sources?: Citation[]
  aliases?: string[]
  summary: GraphSummary
}
export interface GraphEdge {
  id: string
  from: string
  to: string
  label: string
  source: Citation
  sources?: Citation[]
  summary: GraphSummary
}
export interface Graph {
  nodes: GraphNode[]
  edges: GraphEdge[]
  coverage?: {
    documents: number
    pages: number
    chunks: number
    batches: number
  }
}
export interface SimulatedEvent {
  id: string
  ordinal: number
  round: number
  platform: string
  kind: string
  text: string
  parent_id: string | null
  role_id: string
  category: string
  identity: string
  graph_node: string | null
  source: Citation
}
