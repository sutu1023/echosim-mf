<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { api, messageOf, type Project } from './api'
import NetworkMap from './NetworkMap.vue'
import type { Graph, Stage } from './workflow'

const props = defineProps<{ project: Project }>()
const uri = '/projects/' + props.project.id + '/graph'
type GraphStage = Stage<Graph> & {
  progress?: { completed: number; total: number } | null
}
const state = ref<GraphStage | null>(null),
  busy = ref(false),
  problem = ref('')
let timer: number | undefined,
  revision = 0
function stop() {
  window.clearInterval(timer)
  timer = undefined
}
function poll() {
  if (timer === undefined)
    timer = window.setInterval(() => load().catch(() => {}), 1500)
}
async function load() {
  const request = ++revision
  const result = await api<GraphStage>(uri)
  if (request !== revision) return
  // Progress and attempt status change during a rebuild. The published graph is immutable.
  if (state.value?.content && result.version_id === state.value.version_id) {
    result.content = state.value.content
  }
  state.value = result
  if (result.status === 'running') poll()
  else if (!busy.value) stop()
}
async function build() {
  busy.value = true
  problem.value = ''
  poll()
  try {
    await api(uri, { method: 'POST' })
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    busy.value = false
    await load().catch((cause) => {
      problem.value = messageOf(cause)
      stop()
    })
  }
}
onMounted(() => load().catch((cause) => (problem.value = messageOf(cause))))
onUnmounted(() => {
  revision++
  stop()
})
</script>
<template>
  <section class="panel">
    <header class="panel-title">
      <h2>材料关系图谱</h2>
      <span v-if="state?.model" class="pill">{{ state.model }}</span>
    </header>
    <p class="panel-note">按名称或类型查找实体，沿相邻关系回查材料原文。</p>
    <button
      v-if="project.role === 'analyst'"
      class="primary"
      :disabled="busy || state?.status === 'running'"
      @click="build"
    >
      {{
        busy || state?.status === 'running'
          ? '正在从材料构图…'
          : state?.content
            ? '重新构建图谱'
            : '构建图谱'
      }}
    </button>
    <p v-if="state?.status === 'running' && state.progress" role="status">
      已抽取 {{ state.progress.completed }} / {{ state.progress.total }} 批片段
    </p>
    <p v-if="problem || state?.status === 'failed'" class="error" role="alert">
      {{ problem || state?.attempt?.error }}
    </p>
    <p v-if="state?.content?.coverage" class="muted">
      覆盖 {{ state.content.coverage.documents }} 份材料、{{
        state.content.coverage.pages
      }}
      页、{{ state.content.coverage.chunks }} 个片段
    </p>
    <NetworkMap
      v-if="state?.content"
      :project-id="project.id"
      :graph="state.content"
    />
    <p v-else-if="state && !busy" class="empty">尚无已完成的图谱。</p>
  </section>
</template>
