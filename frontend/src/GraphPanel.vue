<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, messageOf, type Project } from './api'
import SourceDetail from './SourceDetail.vue'
import type { Citation, Graph, Stage } from './workflow'

const props = defineProps<{ project: Project }>()
const uri = '/projects/' + props.project.id + '/graph'
const state = ref<Stage<Graph> | null>(null)
const busy = ref(false)
const problem = ref('')
const selected = ref<{ label: string; source: Citation } | null>(null)
const layout = computed(() => {
  const nodes = state.value?.content?.nodes || []
  return nodes.map((node, i) => {
    const angle =
      (2 * Math.PI * i) / Math.max(nodes.length - 1, 1) - Math.PI / 2
    return {
      ...node,
      x: i === 0 ? 330 : 330 + 242 * Math.cos(angle),
      y: i === 0 ? 190 : 190 + 132 * Math.sin(angle),
    }
  })
})
const edges = computed(() =>
  (state.value?.content?.edges || []).map((e) => ({
    ...e,
    a: layout.value.find((n) => n.id === e.from)!,
    b: layout.value.find((n) => n.id === e.to)!,
  })),
)
function points(ax: number, ay: number, bx: number, by: number) {
  const length = Math.max(Math.hypot(bx - ax, by - ay), 1)
  return {
    x1: ax + ((bx - ax) * 19) / length,
    y1: ay + ((by - ay) * 19) / length,
    x2: bx - ((bx - ax) * 22) / length,
    y2: by - ((by - ay) * 22) / length,
  }
}
async function load() {
  state.value = await api<Stage<Graph>>(uri)
}
async function build() {
  busy.value = true
  problem.value = ''
  try {
    state.value = await api<Stage<Graph>>(uri, { method: 'POST' })
    selected.value = null
  } catch (cause) {
    problem.value = messageOf(cause)
    await load().catch(() => {})
  } finally {
    busy.value = false
  }
}
onMounted(() => load().catch((cause) => (problem.value = messageOf(cause))))
</script>
<template>
  <section class="panel">
    <header class="panel-title">
      <h2>材料关系图谱</h2>
      <span v-if="state?.model" class="pill">{{ state.model }}</span>
    </header>
    <p class="panel-note">选择实体或关系，核对生成它的材料片段。</p>
    <button
      v-if="project.role === 'analyst'"
      class="primary"
      :disabled="busy"
      @click="build"
    >
      {{
        busy ? '正在从材料构图…' : state?.content ? '重新构建图谱' : '构建图谱'
      }}
    </button>
    <p v-if="problem || state?.status === 'failed'" class="error" role="alert">
      {{ problem || state?.attempt?.error }}
    </p>
    <p v-if="state && !state.content && !busy" class="empty">
      尚无已完成的图谱。
    </p>
    <template v-if="state?.content">
      <div class="graph-surface">
        <svg
          viewBox="0 0 660 380"
          role="group"
          aria-label="项目材料实体与有向关系图"
        >
          <defs>
            <marker
              id="graph-arrow"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto"
            >
              <path d="M0,0 L10,5 L0,10z" fill="#527d69" />
            </marker>
          </defs>
          <g
            v-for="edge in edges"
            :key="edge.id"
            class="graph-edge"
            @click="selected = edge"
          >
            <title>
              {{ edge.a.label }} → {{ edge.b.label }} · {{ edge.label }}
            </title>
            <line
              v-bind="points(edge.a.x, edge.a.y, edge.b.x, edge.b.y)"
              stroke="transparent"
              stroke-width="15"
            />
            <line
              v-bind="points(edge.a.x, edge.a.y, edge.b.x, edge.b.y)"
              stroke="#6e9483"
              stroke-width="1.8"
              marker-end="url(#graph-arrow)"
            />
          </g>
          <g
            v-for="(node, index) in layout"
            :key="node.id"
            :transform="'translate(' + node.x + ' ' + node.y + ')'"
            class="graph-node"
            tabindex="0"
            role="button"
            :aria-label="'查看实体 ' + node.label"
            @click="selected = node"
            @keydown.enter="selected = node"
          >
            <circle
              :r="index === 0 ? 20 : 14"
              :fill="index === 0 ? '#255840' : '#d9edb9'"
              stroke="#557961"
              stroke-width="2"
            />
            <text y="35" text-anchor="middle">{{ node.label }}</text>
          </g>
        </svg>
      </div>
      <p class="muted">
        {{ layout.length }} 个实体 · {{ edges.length }} 条有向关系
      </p>
      <details class="graph-list">
        <summary>实体与关系清单</summary>
        <div class="actions">
          <button
            v-for="node in layout"
            :key="node.id"
            @click="selected = node"
          >
            {{ node.kind }} · {{ node.label }}
          </button>
        </div>
        <ol>
          <li v-for="edge in edges" :key="edge.id">
            <button @click="selected = edge">
              {{ edge.a.label }} → {{ edge.b.label }} · {{ edge.label }}
            </button>
          </li>
        </ol>
      </details>
      <SourceDetail
        v-if="selected"
        :project-id="project.id"
        :source="selected.source"
        :label="selected.label"
      />
    </template>
  </section>
</template>
