import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { gunzipSync } from 'node:zlib'
import { connectionCounts, materialEdgePaths, placeNodes, rankNodes } from '../src/graphLayout.ts'

const archive = new URL('../../fixtures/wuhan-demo-v1.json.gz', import.meta.url)
const { nodes, edges } = JSON.parse(gunzipSync(readFileSync(archive))).graph.content
const counts = connectionCounts(edges)
const ranked = rankNodes(nodes, counts)

test('GRF-008/009 — rank the entire saved graph, including isolated entities and parallel edges', () => {
  assert.equal(ranked.length, 319)
  assert.equal(edges.length, 356)
  assert.equal(ranked[0].label, '武汉大学')
  assert.equal(counts.get(ranked[0].id), 138)
  assert.equal(counts.get(ranked.at(-1).id) || 0, 0)
  assert.deepEqual(rankNodes([...nodes].reverse(), counts), ranked)
})

test('GRF-011 — reverse and parallel edges keep distinct paths in either input order', () => {
  const between = [
    { id: 'e1', from: 'a', to: 'b' }, { id: 'e2', from: 'b', to: 'a' },
    { id: 'e3', from: 'a', to: 'b' },
  ]
  const points = new Map([['a', { x: 0, y: 0 }], ['b', { x: 100, y: 0 }]])
  const paths = materialEdgePaths(between, points)
  assert.deepEqual(paths, materialEdgePaths([...between].reverse(), points))
  const controls = [...paths.values()].map(d => d.match(/Q (\S+ \S+)/)[1])
  assert.equal(new Set(controls).size, 3)
  assert.match(paths.get('e2'), /^M 100 0 Q .* 0 0$/)
})

for (const compact of [false, true]) {
  test('GRF-008 — overview labels stay within the canvas and clear one another, compact=' + compact, () => {
    const overview = ranked.slice(0, compact ? 8 : 16)
    const scene = placeNodes(overview, compact)
    assert.deepEqual(placeNodes(overview, compact), scene)
    assert.equal(scene.points.size, overview.length)
    assert.equal(scene.labels.size, overview.length)
    const boxes = []
    for (const [id, label] of scene.labels) {
      const point = scene.points.get(id)
      const x = point.x + label.x, y = point.y + label.y
      const halfWidth = Array.from(label.text).length * 7
      const box = [x - halfWidth, y - 13, x + halfWidth, y + 2]
      assert.ok(box[0] >= 0 && box[1] >= 0 && box[2] <= scene.width && box[3] <= scene.height)
      for (const other of boxes) {
        assert.ok(box[0] >= other[2] || box[2] <= other[0] || box[1] >= other[3] || box[3] <= other[1])
      }
      boxes.push(box)
    }
  })
}
