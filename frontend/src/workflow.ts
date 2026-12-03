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
export interface GraphNode {
  id: string
  label: string
  kind: string
  source: Citation
}
export interface GraphEdge {
  id: string
  from: string
  to: string
  label: string
  source: Citation
}
export interface Graph {
  nodes: GraphNode[]
  edges: GraphEdge[]
}
