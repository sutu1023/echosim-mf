<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { connectionCounts, materialEdgePaths, placeNodes, rankNodes, type Point } from './graphLayout'
import SourceDetail from './SourceDetail.vue'
import type {
  Citation,
  Graph,
  GraphNode,
  GraphEdge,
  SimulatedEvent,
} from './workflow'

const props = defineProps<{
  projectId: string
  graph: Graph
  events?: SimulatedEvent[]
  round?: number
}>()
const emit = defineEmits<{ event: [event: SimulatedEvent] }>()
const mobile = window.matchMedia('(max-width: 760px)')
const compact = ref(mobile.matches)
function resize() { compact.value = mobile.matches }
onMounted(() => mobile.addEventListener('change', resize))
onUnmounted(() => mobile.removeEventListener('change', resize))
const batch = ref(0)
const offset = ref<Point>({ x: 0, y: 0 })
const query = ref(''),
  kind = ref(''),
  center = ref(''),
  zoom = ref(1)
const selected = ref<GraphNode | GraphEdge | null>(null),
  citation = ref<Citation | null>(null)
const card = ref<HTMLElement | null>(null)
let opener: HTMLElement | SVGElement | null = null
let previousNode: { node: GraphNode; citation: Citation | null; edgeId: string } | null = null
const selectedSources = computed(() => selected.value?.sources?.length
  ? selected.value.sources : selected.value ? [selected.value.source] : [])
const summarySources = computed(() => {
  const refs = new Map(selectedSources.value.map(s => [s.id, s]))
  return (selected.value?.summary.source_ids || []).flatMap(id => refs.get(id) || [])
})
const otherSources = computed(() => selectedSources.value.filter(s => !selected.value?.summary.source_ids.includes(s.id)))
const palette = [
  '#316851',
  '#5584a4',
  '#b37a38',
  '#8064a0',
  '#4a9290',
  '#ad6471',
  '#63824b',
]
const kinds = computed(() =>
  [...new Set(props.graph.nodes.map((n) => n.kind))].sort(),
)
const nodeMap = computed(() => new Map(props.graph.nodes.map((n) => [n.id, n])))
const degree = computed(() => connectionCounts(props.graph.edges))
const ranked = computed(() => rankNodes(props.graph.nodes, degree.value))
const matches = computed(() => {
  const term = query.value.trim().toLowerCase()
  return ranked.value.filter((n) =>
    (!kind.value || n.kind === kind.value) &&
    (!term || [n.label, ...(n.aliases || [])].some(name => name.toLowerCase().includes(term))),
  )
})
const neighborEdges = computed(() => props.graph.edges.filter(
  e => e.from === center.value || e.to === center.value,
))
const neighbors = computed(() => {
  const ids = new Set(neighborEdges.value.map(e => e.from === center.value ? e.to : e.from))
  return ranked.value.filter(n => n.id !== center.value && ids.has(n.id))
})
const pages = computed(() => Math.max(1, Math.ceil(neighbors.value.length / 8)))
const visible = computed(() => {
  const main = nodeMap.value.get(center.value)
  if (!main) return matches.value.slice(0, compact.value ? 8 : 16)
  return [main, ...neighbors.value.slice(batch.value * 8, (batch.value + 1) * 8)]
})
const scene = computed(() => placeNodes(visible.value, compact.value))
const layout = computed(() => scene.value.points)
function within(nodes: GraphNode[]) {
  const ids = new Set(nodes.map(n => n.id))
  return props.graph.edges.filter(e => ids.has(e.from) && ids.has(e.to))
}
const edges = computed(() => within(visible.value))
const edgePaths = computed(() => materialEdgePaths(edges.value, layout.value))
const listedEdges = computed(() => within(matches.value))
const viewbox = computed(() => {
  const { width, height } = scene.value
  const w = width / zoom.value, h = height / zoom.value
  return [(width - w) / 2 + offset.value.x, (height - h) / 2 + offset.value.y, w, h].join(' ')
})
function homeCamera() {
  zoom.value = 1
  offset.value = { x: 0, y: 0 }
}
async function inspect(item: GraphNode | GraphEdge, event: Event) {
  const trigger = event.currentTarget as SVGElement | HTMLElement
  if (card.value?.contains(trigger) && selected.value && 'kind' in selected.value) {
    previousNode = { node: selected.value, citation: citation.value, edgeId: item.id }
  } else {
    previousNode = null
    opener = trigger
  }
  selected.value = item
  citation.value = summarySources.value[0] || null
  if ('kind' in item && center.value !== item.id) {
    center.value = item.id
    batch.value = 0
    homeCamera()
  }
  await nextTick()
  if (selected.value?.id !== item.id || !card.value) return
  card.value.focus({ preventScroll: true })
  if (!compact.value) card.value.scrollIntoView({ block: 'nearest', inline: 'nearest' })
}
function label(id: string) { return nodeMap.value.get(id)?.label || id }
function relation(edge: GraphEdge) { return `${label(edge.from)} → ${edge.label} → ${label(edge.to)}` }
function locate(id: string, event: Event) {
  const node = nodeMap.value.get(id)
  if (node) inspect(node, event)
  else overview()
}
function clearSelection() {
  selected.value = null
  citation.value = null
  opener = null
  previousNode = null
}
async function dismiss() {
  if (!selected.value) return
  if (previousNode) {
    const previous = previousNode
    previousNode = null
    selected.value = previous.node
    citation.value = previous.citation
    await nextTick()
    const button = card.value?.querySelector<HTMLElement>(`[data-neighbor="${CSS.escape(previous.edgeId)}"]`)
    const details = button?.closest('details')
    if (details) details.open = true
    button?.focus()
    return
  }
  const trigger = opener
  clearSelection()
  await nextTick()
  if (trigger?.isConnected) trigger.focus()
}
function showEvent(event: SimulatedEvent) {
  clearSelection()
  emit('event', event)
}
function overview() {
  center.value = ''
  batch.value = 0
  clearSelection()
  homeCamera()
}
function reset() {
  query.value = ''
  kind.value = ''
  overview()
}
watch([query, kind], overview)
watch(() => props.graph, reset)
function pan(dx: number, dy: number) {
  const { width, height } = scene.value
  offset.value = {
    x: Math.max(-width / 2, Math.min(width / 2, offset.value.x + dx)),
    y: Math.max(-height / 2, Math.min(height / 2, offset.value.y + dy)),
  }
}
let dragging: { pointer: number; x: number; y: number } | null = null
function startPan(event: PointerEvent) {
  if (event.button !== 0 || (event.target as Element).closest('[role="button"], .graph-edge')) return
  const svg = event.currentTarget as SVGSVGElement
  dragging = { pointer: event.pointerId, x: event.clientX, y: event.clientY }
  svg.setPointerCapture(event.pointerId)
}
function movePan(event: PointerEvent) {
  if (dragging?.pointer !== event.pointerId) return
  const matrix = (event.currentTarget as SVGSVGElement).getScreenCTM()
  if (!matrix) return
  pan((dragging.x - event.clientX) / matrix.a, (dragging.y - event.clientY) / matrix.d)
  dragging.x = event.clientX
  dragging.y = event.clientY
}
const actors = computed(() => {
  const active = new Map<string, SimulatedEvent>()
  for (const e of props.events || []) active.set(e.role_id, e)
  const out = new Map<string, Point & { event: SimulatedEvent }>()
  let index = 0
  for (const [id, e] of active) {
    const anchor = layout.value.get(e.graph_node || '')
    const angle = index++ * 2.39996
    out.set(id, {
      event: e,
      x: (anchor?.x ?? scene.value.width / 2) + (anchor ? 16 : scene.value.width * .45) * Math.cos(angle),
      y: (anchor?.y ?? scene.value.height / 2) + (anchor ? 16 : scene.value.height * .44) * Math.sin(angle),
    })
  }
  return out
})
const interactions = computed(() => {
  const history = new Map((props.events || []).map((e) => [e.id, e]))
  return (props.events || []).flatMap((event) => {
    const parent = history.get(event.parent_id || '')
    if (!parent) return []
    const a = actors.value.get(parent.role_id)!,
      b = actors.value.get(event.role_id)!
    const offset = 6 + (event.ordinal % 10)
    const d =
      a === b
        ? 'M' + a.x + ' ' + a.y + 'c-20 -24 22 -24 1 0'
        : 'M' +
          a.x +
          ' ' +
          a.y +
          'Q' +
          ((a.x + b.x) / 2 + offset) +
          ' ' +
          ((a.y + b.y) / 2 - offset) +
          ' ' +
          b.x +
          ' ' +
          b.y
    return [{ event, parent, d }]
  })
})
</script>
<template>
  <div class="network-map" @keydown.esc="dismiss">
    <div class="network-controls">
      <label
        >搜索实体<input v-model="query" type="search" placeholder="名称或别名"
      /></label>
      <label
        >实体类型<select v-model="kind">
          <option value="">全部类型</option>
          <option v-for="k in kinds" :key="k">{{ k }}</option>
        </select></label
      >
      <label
        >定位实体<select
          :value="center"
          @change="locate(($event.target as HTMLSelectElement).value, $event)"
        >
          <option value="">选择实体</option>
          <option v-for="n in matches" :key="n.id" :value="n.id">
            {{ n.label }}
          </option>
        </select></label
      >
      <button type="button" @click="reset">全图</button>
      <button
        type="button"
        aria-label="放大图谱"
        :disabled="zoom >= 4"
        @click="zoom = Math.min(4, zoom + 0.5)"
      >
        ＋
      </button>
      <button
        type="button"
        aria-label="缩小图谱"
        :disabled="zoom <= 1"
        @click="zoom = Math.max(1, zoom - 0.5)"
      >
        −
      </button>
    </div>
    <div v-if="center" class="neighbor-nav">
      <strong>{{ label(center) }}</strong>
      <span>{{ neighbors.length }} 个邻居 · {{ neighborEdges.length }} 条相邻关系</span>
      <template v-if="pages > 1">
        <button :disabled="batch === 0" @click="batch--">上一批邻居</button>
        <span>第 {{ batch + 1 }} / {{ pages }} 批</span>
        <button :disabled="batch + 1 >= pages" @click="batch++">下一批邻居</button>
      </template>
    </div>
    <div class="graph-frame" :class="{ 'has-selection': selected }">
    <div class="graph-surface">
      <svg :viewBox="viewbox" :style="{ aspectRatio: scene.width + '/' + scene.height }"
        role="group" aria-label="材料实体及有向关系图" tabindex="0"
        @pointerdown="startPan" @pointermove="movePan" @lostpointercapture="dragging = null"
        @keydown.left.self.prevent="pan(-35, 0)" @keydown.right.self.prevent="pan(35, 0)"
        @keydown.up.self.prevent="pan(0, -35)" @keydown.down.self.prevent="pan(0, 35)">
        <desc>拖动画布或按方向键平移。</desc>
        <defs>
          <marker
            id="sim-arrow"
            viewBox="0 0 8 8"
            refX="6"
            refY="4"
            markerWidth="4"
            markerHeight="4"
            orient="auto"
          >
            <path d="M0 0L8 4L0 8z" fill="#ab5335" />
          </marker>
          <marker
            id="material-arrow"
            viewBox="0 0 10 10"
            refX="12"
            refY="5"
            markerWidth="5"
            markerHeight="5"
            orient="auto"
          >
            <path d="M0 0L10 5L0 10z" fill="#688775" />
          </marker>
        </defs>
        <g
          v-for="e in edges"
          :key="e.id"
          class="graph-edge"
          role="button" tabindex="0" :aria-label="'查看材料关系 ' + relation(e)"
          :aria-pressed="!!selected && 'from' in selected && selected.id === e.id" :data-edge-id="e.id"
          @click="inspect(e, $event)" @keydown.enter.prevent="inspect(e, $event)" @keydown.space.prevent="inspect(e, $event)"
        >
          <title>{{ relation(e) }}</title>
          <path class="edge-hit" :d="edgePaths.get(e.id)" />
          <path
            class="edge-stroke" :d="edgePaths.get(e.id)" fill="none"
            marker-end="url(#material-arrow)"
            :stroke="
              e.from === center || e.to === center ? '#396d54' : '#b2c5b7'
            "
            :stroke-width="e.from === center || e.to === center ? 2 : 0.8"
          />
        </g>
        <path
          v-for="a in interactions"
          :key="a.event.id"
          :d="a.d"
          class="flow-link"
          fill="none"
          :stroke="a.event.round === round ? '#ad402b' : '#c89776'"
          :stroke-width="a.event.round === round ? 3 : 1.2"
          :opacity="a.event.round === round ? 1 : 0.26"
          marker-end="url(#sim-arrow)"
          role="button"
          tabindex="0"
          :aria-label="'查看模拟传播 #' + a.event.ordinal"
          @click="showEvent(a.event)"
          @keydown.enter="showEvent(a.event)"
        >
          <title>
            {{ a.parent.identity }} → {{ a.event.identity }} · #{{
              a.event.ordinal
            }}
          </title>
        </path>
        <g
          v-for="n in visible"
          :key="n.id"
          :transform="
            'translate(' + layout.get(n.id)!.x + ' ' + layout.get(n.id)!.y + ')'
          "
          class="graph-node material-node"
          tabindex="0"
          role="button"
          :aria-label="'查看实体 ' + n.label"
          :aria-pressed="!!selected && 'kind' in selected && selected.id === n.id"
          @click="inspect(n, $event)"
          @keydown.enter.prevent="inspect(n, $event)" @keydown.space.prevent="inspect(n, $event)"
        >
          <title>{{ n.kind }} · {{ n.label }}</title>
          <circle
            :r="
              n.id === center
                ? 8
                : 3 + Math.min(6, Math.sqrt(degree.get(n.id) || 0))
            "
            :fill="palette[kinds.indexOf(n.kind) % palette.length]"
            :stroke="n.id === center ? '#183b2c' : 'white'"
          />
          <text v-if="scene.labels.has(n.id)" :x="scene.labels.get(n.id)!.x" :y="scene.labels.get(n.id)!.y" text-anchor="middle">
            {{ scene.labels.get(n.id)!.text }}
          </text>
        </g>
        <g
          v-for="[id, actor] in actors"
          :key="id"
          class="graph-node"
          role="button"
          tabindex="0"
          :aria-label="'查看模拟角色 ' + actor.event.identity"
          @click="showEvent(actor.event)"
          @keydown.enter="showEvent(actor.event)"
        >
          <circle
            :cx="actor.x"
            :cy="actor.y"
            :r="actor.event.round === round ? 6 : 4"
            fill="#d06a3f"
            stroke="#fff"
            stroke-width="1.5"
          />
          <title>{{ actor.event.identity }} · #{{ actor.event.ordinal }}</title>
        </g>
      </svg>
    </div>
    <aside v-if="selected" ref="card" class="graph-selection" tabindex="-1"
      aria-label="材料图谱详情" :data-selection-id="selected.id">
      <header>
        <span>{{ 'kind' in selected ? '实体详情' : '关系详情' }}</span>
        <button type="button" aria-label="关闭图谱详情" @click="dismiss">关闭</button>
      </header>
      <h4>{{ 'kind' in selected ? selected.label : relation(selected) }}</h4>
      <p v-if="'kind' in selected" class="selection-kind">
        {{ selected.kind }}<template v-if="selected.aliases?.length"> · {{ selected.aliases.join('、') }}</template>
      </p>
      <strong class="summary-method">{{ selected.summary.method === 'model' ? '模型摘要' : '材料摘编' }}</strong>
      <p class="summary-body">{{ selected.summary.text }}</p>
      <div v-if="summarySources.length" class="summary-sources">
        <strong>摘要依据</strong>
        <button v-for="s in summarySources" :key="s.id" type="button"
          :aria-pressed="citation?.id === s.id" :data-source-id="s.id" @click="citation = s">
          第 {{ s.page }} 页
        </button>
      </div>
      <SourceDetail v-if="citation" :project-id="projectId" :source="citation" label="材料摘录" />
      <details v-if="otherSources.length">
        <summary>其他材料出处（{{ otherSources.length }}）</summary>
        <div class="network-scroll">
          <button v-for="s in otherSources" :key="s.id" type="button" :data-source-id="s.id"
            :aria-pressed="citation?.id === s.id" @click="citation = s">材料 · 第 {{ s.page }} 页</button>
        </div>
      </details>
      <details v-if="'kind' in selected && neighborEdges.length">
        <summary>查看相邻关系（{{ neighborEdges.length }}）</summary>
        <div class="network-scroll">
          <button v-for="edge in neighborEdges" :key="edge.id" type="button" :data-neighbor="edge.id"
            @click="inspect(edge, $event)">
            {{ label(edge.from) }} → {{ label(edge.to) }} · {{ edge.label }}
          </button>
        </div>
      </details>
    </aside>
    </div>
    <p class="muted">
      显示 {{ visible.length }} 个实体、{{ edges.length }} 条材料关系 · 全图 {{ graph.nodes.length }} 个实体、{{ graph.edges.length }} 条材料关系<span
        v-if="events"
      >
        · {{ actors.size }} 个已发言角色 ·
        {{ interactions.length }} 条模拟传播</span
      >
    </p>
    <details class="graph-list">
      <summary>实体与关系清单</summary>
      <div class="network-scroll">
        <button v-for="n in matches" :key="n.id" @click="locate(n.id, $event)">
          {{ n.kind }} · {{ n.label }}
        </button>
      </div>
      <ol class="network-scroll">
        <li v-for="e in listedEdges" :key="e.id">
          <button @click="inspect(e, $event)">
            {{ label(e.from) }} → {{ label(e.to) }} · {{ e.label }}
          </button>
        </li>
      </ol>
    </details>
  </div>
</template>
