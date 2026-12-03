<script setup lang="ts">
import EventFeed from './EventFeed.vue'
import { onMounted, onUnmounted, ref } from 'vue'
import { api, messageOf, type Project } from './api'

const props = defineProps<{ project: Project }>()
const base = '/projects/' + props.project.id
type Environment = { id: string; rounds: number; created_at: string }
type Run = {
  run_id: string
  environment_id: string
  status: string
  rounds: number
  completed_steps: number
  total_steps: number
  error: string | null
  created_at: string
}
const names: Record<string, string> = {
  queued: '已排队',
  running: '运行中',
  completed: '已完成',
  failed: '运行失败',
}
const envs = ref<Environment[]>([]),
  selectedEnv = ref('')
const runs = ref<Run[]>([]),
  current = ref<Run | null>(null)
const busy = ref(false),
  problem = ref('')
const keyStorage = 'echosim-mf:launch:' + props.project.id
let timer: number | undefined
async function reveal(id: string) {
  const run = await api<Run>(base + '/runs/' + id)
  if (!current.value || current.value.run_id === id) current.value = run
}
async function choose(id: string) {
  current.value = null
  await reveal(id)
}
async function load() {
  envs.value = await api(base + '/environments')
  selectedEnv.value = envs.value[0]?.id || ''
  runs.value = await api(base + '/runs')
  if (runs.value.length) await choose(runs.value[0].run_id)
}
async function start() {
  busy.value = true
  problem.value = ''
  const stored = sessionStorage.getItem(keyStorage)
  let pending = stored ? JSON.parse(stored) : null
  if (!pending || pending.environment !== selectedEnv.value) {
    pending = { environment: selectedEnv.value, key: crypto.randomUUID() }
    sessionStorage.setItem(keyStorage, JSON.stringify(pending))
  }
  try {
    const run = await api<Run>(base + '/runs', {
      method: 'POST',
      body: { environment_id: selectedEnv.value, idempotency_key: pending.key },
    })
    sessionStorage.removeItem(keyStorage)
    current.value = run
    runs.value = await api(base + '/runs')
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}
onMounted(() => {
  load().catch((cause) => (problem.value = messageOf(cause)))
  timer = window.setInterval(() => {
    const run = current.value
    if (run && ['queued', 'running'].includes(run.status))
      reveal(run.run_id).catch((cause) => (problem.value = messageOf(cause)))
  }, 1500)
})
onUnmounted(() => window.clearInterval(timer))
</script>
<template>
  <section class="panel">
    <header class="panel-title">
      <h2>双平台推演</h2>
      <span v-if="current" class="pill">{{
        names[current.status] || current.status
      }}</span>
    </header>
    <p class="panel-note">从已保存的环境启动推演，查看运行进度和历史记录。</p>
    <form
      v-if="project.role === 'analyst'"
      class="reader-controls"
      @submit.prevent="start"
    >
      <label
        >环境快照<select v-model="selectedEnv" required>
          <option value="" disabled>请先保存环境</option>
          <option v-for="e in envs" :value="e.id" :key="e.id">
            {{ new Date(e.created_at).toLocaleString('zh-CN') }} · 各
            {{ e.rounds }} 轮 · {{ e.id.slice(0, 6) }}
          </option>
        </select></label
      >
      <button class="primary" :disabled="busy || !selectedEnv">
        {{ busy ? '正在提交…' : '启动推演' }}
      </button>
    </form>
    <p v-if="problem" class="error" role="alert">{{ problem }}</p>
    <label v-if="runs.length" class="history-selector"
      >历史运行<select
        :value="current?.run_id"
        @change="choose(($event.target as HTMLSelectElement).value)"
      >
        <option v-for="r in runs" :key="r.run_id" :value="r.run_id">
          {{ new Date(r.created_at).toLocaleString('zh-CN') }} ·
          {{ r.run_id.slice(0, 8) }}
        </option>
      </select></label
    >
    <div v-if="current" class="scenario-box">
      <small>运行标识 {{ current.run_id }}</small>
      <h3>
        {{ names[current.status] || current.status }} ·
        {{ current.completed_steps }} / {{ current.total_steps }} 个决策
      </h3>
      <progress
        :max="current.total_steps"
        :value="current.completed_steps"
      ></progress>
      <p v-if="current.error" class="error">{{ current.error }}</p>
    </div>
    <p v-else class="empty">此项目尚无运行。</p>
    <EventFeed
      v-if="current"
      :project-id="project.id"
      :run-id="current.run_id"
      :progress="current.completed_steps"
    />
  </section>
</template>
