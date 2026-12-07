<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, messageOf } from './api'
import { platformName } from './research'
import type { Graph, SimulatedEvent } from './workflow'
import NetworkMap from './NetworkMap.vue'
import SourceDetail from './SourceDetail.vue'
const props = defineProps<{
  projectId: string
  runId: string
  rounds: number
  progress: number
}>()
type Layer = {
  graph_version: string
  announcement: string
  round: number
  events: SimulatedEvent[]
}
const round = ref(1),
  showPropagation = ref(true),
  layer = ref<Layer | null>(null),
  graph = ref<Graph | null>(null)
const version = ref(''),
  chosen = ref<SimulatedEvent | null>(null),
  problem = ref(''),
  loading = ref(true)
const parent = computed(() =>
  layer.value?.events.find((e) => e.id === chosen.value?.parent_id),
)
const latest = computed(
  () => layer.value?.events.filter((e) => e.round === round.value) || [],
)
let revision = 0
watch(
  () => [props.projectId, props.runId, props.progress, round.value],
  async () => {
    const current = ++revision
    loading.value = true
    if (layer.value?.round !== round.value) {
      layer.value = null
      chosen.value = null
    }
    try {
      const base = '/projects/' + props.projectId
      const next = await api<Layer>(
        base + '/runs/' + props.runId + '/propagation?round=' + round.value,
      )
      if (revision !== current) return
      if (version.value !== next.graph_version) {
        const previous = await api<Graph>(
          base + '/graph/' + encodeURIComponent(next.graph_version),
        )
        if (revision !== current) return
        graph.value = previous
        version.value = next.graph_version
      }
      layer.value = next
      problem.value = ''
    } catch (cause) {
      if (revision === current) problem.value = messageOf(cause)
    } finally {
      if (revision === current) loading.value = false
    }
  },
  { immediate: true },
)
</script>
<template>
  <section class="propagation-panel">
    <div class="panel-title">
      <h3>逐轮传播图</h3>
      <span class="pill">模拟传播</span>
    </div>
    <div class="network-controls">
      <button type="button" aria-label="显示模拟传播层" :aria-pressed="showPropagation" @click="showPropagation=!showPropagation">
        {{ showPropagation ? '隐藏模拟传播层' : '显示模拟传播层' }}
      </button>
      <label
        >查看轮次<select v-model.number="round">
          <option v-for="n in rounds" :key="n" :value="n">第 {{ n }} 轮</option>
        </select></label
      >
      <button :disabled="round === 1" @click="round--">上一轮</button
      ><button :disabled="round === rounds" @click="round++">下一轮</button>
    </div>
    <p v-if="problem" class="error">{{ problem }}</p>
    <p v-else-if="!layer && loading" class="muted">正在读取传播记录…</p>
    <template v-if="graph">
      <p v-if="layer"><b>假设公告</b>　{{ layer.announcement }}</p>
      <p class="network-legend">
        <span>材料实体与关系</span><span v-if="showPropagation">截至本轮的模拟传播</span
        ><span v-if="showPropagation">本轮新增</span>
      </p>
      <NetworkMap
        :project-id="projectId"
        :graph="graph"
        :events="showPropagation ? layer?.events : undefined"
        :round="round"
        @event="chosen = $event"
      />
      <label v-if="showPropagation && layer"
        >本轮发言<select
          :value="chosen?.id || ''"
          @change="
            chosen =
              layer.events.find(
                (e) => e.id === ($event.target as HTMLSelectElement).value,
              ) || null
          "
        >
          <option value="">选择发言（{{ latest.length }}）</option>
          <option v-for="e in latest" :key="e.id" :value="e.id">
            #{{ e.ordinal }} · {{ platformName(e.platform) }} · {{ e.identity }}
          </option>
        </select></label
      >
      <article v-if="showPropagation && chosen" class="source-text">
        <header>
          <strong>模拟发言 #{{ chosen.ordinal }} · {{ chosen.identity }}</strong
          ><button @click="chosen = null">关闭</button>
        </header>
        <small
          >{{ chosen.category }} · {{ platformName(chosen.platform) }} · 第
          {{ chosen.round }} 轮</small
        >
        <p>{{ chosen.text }}</p>
        <button v-if="parent" @click="chosen = parent">
          查看关联原帖 #{{ parent.ordinal }}
        </button>
        <SourceDetail
          :project-id="projectId"
          :source="chosen.source"
          label="角色画像依据"
        />
      </article>
    </template>
  </section>
</template>
