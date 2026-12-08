import type { GraphEdge, GraphNode } from './workflow'

export type Point = { x: number; y: number }
type Label = Point & { text: string }
type Box = { left: number; top: number; right: number; bottom: number }

export function connectionCounts(edges: GraphEdge[]) {
  const result = new Map<string, number>()
  function count(id: string) { result.set(id, (result.get(id) || 0) + 1) }
  for (const edge of edges) {
    count(edge.from)
    if (edge.to !== edge.from) count(edge.to)
  }
  return result
}

export function rankNodes(nodes: GraphNode[], counts: Map<string, number>) {
  return [...nodes].sort((a, b) =>
    (counts.get(b.id) || 0) - (counts.get(a.id) || 0) || a.id.localeCompare(b.id, 'en'),
  )
}

export function materialEdgePaths(edges: GraphEdge[], points: Map<string, Point>) {
  const groups = new Map<string, GraphEdge[]>()
  for (const edge of edges) {
    const pair = JSON.stringify([edge.from, edge.to].sort())
    const group = groups.get(pair)
    if (group) group.push(edge)
    else groups.set(pair, [edge])
  }
  const paths = new Map<string, string>()
  for (const group of groups.values()) {
    group.sort((a, b) => a.id.localeCompare(b.id, 'en'))
    group.forEach((edge, index) => {
      const a = points.get(edge.from)!, b = points.get(edge.to)!
      const lane = index - (group.length - 1) / 2
      const dx = b.x - a.x, dy = b.y - a.y, distance = Math.hypot(dx, dy) || 1
      // All directions share one normal, so a reverse edge has its own lane too.
      const bend = lane * (edge.from < edge.to ? 1 : -1) * 48
      const x = (a.x + b.x) / 2 - dy / distance * bend
      const y = (a.y + b.y) / 2 + dx / distance * bend
      paths.set(edge.id, `M ${a.x} ${a.y} Q ${x} ${y} ${b.x} ${b.y}`)
    })
  }
  return paths
}

function overlaps(a: Box, b: Box) {
  return a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top
}

export function placeNodes(nodes: GraphNode[], compact: boolean) {
  const width = compact ? 380 : 920
  const height = compact ? 410 : 450
  const points = new Map<string, Point>()
  const labels = new Map<string, Label>()
  const occupied: Box[] = []
  const cx = width / 2, cy = height / 2
  // The main entity stays in the middle. A second ring is only needed in a large overview.
  const inner = nodes.length > 9 ? 5 : 0
  nodes.forEach((node, index) => {
    let x = cx, y = cy
    if (index > 0) {
      const inside = index <= inner
      const count = inside ? inner : nodes.length - inner - 1
      const slot = inside ? index - 1 : index - inner - 1
      const angle = -Math.PI / 2 + (slot + (inside ? 0.5 : 0)) * 2 * Math.PI / count
      x += width * (inside ? .22 : .39) * Math.cos(angle)
      y += height * (inside ? .21 : .37) * Math.sin(angle)
    }
    points.set(node.id, { x, y })
    occupied.push({ left: x - 11, right: x + 11, top: y - 11, bottom: y + 11 })
  })
  for (const node of nodes) {
    const anchor = points.get(node.id)!
    const maxChars = compact ? 7 : 11
    const chars = Array.from(node.label)
    const text = chars.length > maxChars ? chars.slice(0, maxChars - 1).join('') + '…' : node.label
    // Reserve full-width glyphs and a small halo even for mixed Latin/Chinese names.
    const half = Array.from(text).length * 7.5 + 4
    const x = Math.max(half + 3, Math.min(width - half - 3, anchor.x))
    for (const dy of [-18, 26, -36, 44]) {
      const y = anchor.y + dy
      const box = { left: x - half, right: x + half, top: y - 14, bottom: y + 4 }
      if (box.top < 1 || box.bottom > height || occupied.some(area => overlaps(area, box))) continue
      occupied.push(box)
      labels.set(node.id, { text, x: x - anchor.x, y: dy })
      break
    }
  }
  return { width, height, points, labels }
}
