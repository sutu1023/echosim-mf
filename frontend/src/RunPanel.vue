<script setup lang="ts">
import EventFeed from './EventFeed.vue'
import ReplayPanel from './ReplayPanel.vue'
import RoundPropagation from './RoundPropagation.vue'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { currentTarget, navigate, settleSharedTarget } from './navigation'
import { pagesBuild, tabSession } from './pagesRuntime'
import ShareLink from './ShareLink.vue'
import { api, ApiError, messageOf, type DemoTokenQuota, type Project } from './api'

const props = defineProps<{ project: Project; initialRun?: string; quota?: DemoTokenQuota }>()
const emit = defineEmits<{ runProgress: [] }>()
const base = '/projects/' + props.project.id
type Environment = {
  id: string
  rounds: number
  created_at: string
  total_steps?: number
  role_count: number
  profile?: 'full' | 'quick'
}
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
const estimate = computed(() => {
  const env = envs.value.find(item => item.id === selectedEnv.value)
  return env ? (env.total_steps ?? env.rounds * 4) * 2100 : 0
})
const resumeEstimate = computed(() =>
  current.value ? (current.value.total_steps - current.value.completed_steps) * 2100 : 0,
)
const busy = ref(false),
  problem = ref('')
const keyStorage = pagesBuild
  ? 'echosim:workspace-launch:' + tabSession()?.scope + ':' + props.project.id
  : 'echosim-mf:launch:' + props.project.id
let timer: number | undefined
const selectedRun = ref('')
const view = ref<'events' | 'propagation' | 'replay'>('events')
const eventRound = ref(1)
let selectionRevision = 0
let polling = false
let mounted = true

async function reveal(id: string, revision: number) {
  try {
    const run = await api<Run>(base + '/runs/' + id)
    if (revision === selectionRevision && selectedRun.value === id) {
      if (props.quota && run.run_id !== props.project.demo_run_id) emit('runProgress')
      current.value = run
      settleSharedTarget(props.project.id, id)
    }
  } catch (cause) {
    if (revision === selectionRevision && selectedRun.value === id) {
      if (cause instanceof ApiError && [403, 404].includes(cause.status)) settleSharedTarget(props.project.id, id)
      problem.value = messageOf(cause)
    }
  }
}

async function choose(id: string, replace = false) {
  if (!mounted || !id) return
  const revision = ++selectionRevision
  view.value = 'events'
  eventRound.value = 1
  selectedRun.value = id
  if (pagesBuild && currentTarget.value.projectId === props.project.id && currentTarget.value.stage === 'run') {
    navigate({ ...currentTarget.value, runId: id }, replace)
  }
  current.value = null
  problem.value = ''
  await reveal(id, revision)
}

async function retry() {
  if (!current.value) return
  const id = current.value.run_id,
    revision = selectionRevision
  try {
    await api(base + '/runs/' + id + '/resume', { method: 'POST' })
    if (revision === selectionRevision) await reveal(id, revision)
  } catch (cause) {
    if (revision === selectionRevision) problem.value = messageOf(cause)
  }
}

async function load() {
  envs.value = await api(base + '/environments')
  selectedEnv.value = envs.value[0]?.id || ''
  runs.value = await api(base + '/runs')
  await choose(props.initialRun || runs.value[0]?.run_id || '', true)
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
    await choose(run.run_id)
    runs.value = await api(base + '/runs')
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}
watch(() => props.initialRun, (id) => {
  if (pagesBuild && id && id !== selectedRun.value) choose(id, true)
})
onMounted(() => {
  load().catch((cause) => (problem.value = messageOf(cause)))
  timer = window.setInterval(() => {
    const run = current.value
    if (run && !polling && ['queued', 'running'].includes(run.status)) {
      polling = true
      reveal(run.run_id, selectionRevision).finally(() => {
        polling = false
      })
    }
  }, 1500)
})
onUnmounted(() => {
  mounted = false
  selectionRevision++
  window.clearInterval(timer)
})
</script>
<template>
  <section class="panel run-panel">
    <header class="panel-title">
      <h2>双平台推演</h2>
      <span v-if="current" class="pill">{{
        names[current.status] || current.status
      }}</span>
      <span v-if="current && current.run_id === project.demo_run_id" class="run-origin">
        预置案例回放 · EchoSim 预先运行
      </span>
    </header>
    <form
      v-if="project.role === 'analyst'"
      class="reader-controls"
      @submit.prevent="start"
    >
      <label
        >环境快照<select v-model="selectedEnv" required>
          <option value="" disabled>请先保存环境</option>
          <option v-for="e in envs" :value="e.id" :key="e.id">
            {{
              e.profile === 'quick'
                ? '快速'
                : e.profile === 'full'
                  ? '完整'
                  : '自定义'
            }}
            · {{ e.role_count }} 名角色 · 各 {{ e.rounds }} 轮 ·
            {{ e.total_steps || e.rounds * 4 }} 个决策 ·
            {{ e.id.slice(0, 6) }}
          </option>
        </select></label
      >
      <button class="primary" :disabled="busy || !selectedEnv || quota?.remaining === 0">
        {{
          busy ? '正在提交…' : project.demo_run_id ? '启动新的推演' : '启动推演'
        }}
      </button>
    </form>
    <p v-if="quota && project.role === 'analyst' && estimate" class="panel-note">
      本场推演预计使用 {{ estimate.toLocaleString('zh-CN') }} token。
      <span v-if="quota.remaining === 0">{{ quota.reserved ? '可用额度已被进行中的请求预留，结算后可再试。' : '体验额度已用尽，可继续查看已有结果。' }}</span>
      <span v-else-if="quota.remaining < estimate">剩余额度低于估算，本场推演可能中途停止。</span>
    </p>
    <p v-if="problem" class="error" role="alert">{{ problem }}</p>
    <div v-if="runs.length" class="run-overview">
      <label class="history-selector">历史运行
        <select :value="selectedRun" @change="choose(($event.target as HTMLSelectElement).value)">
          <option v-for="r in runs" :key="r.run_id" :value="r.run_id">
            {{ new Date(r.created_at).toLocaleString('zh-CN') }} ·
            {{ r.run_id === project.demo_run_id ? '预置案例回放 · ' : '' }}
            {{ r.run_id.slice(0, 8) }}
          </option>
        </select>
      </label>
      <ShareLink v-if="pagesBuild && current" :project-id="project.id" :run-id="current.run_id" />
      <div v-if="current?.status === 'completed'" class="run-completion">
        <strong>{{ current.completed_steps }} / {{ current.total_steps }} 个决策</strong>
        <small>运行标识 {{ current.run_id }}</small>
      </div>
    </div>
    <div v-if="current && current.status !== 'completed'" class="scenario-box">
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
      <p v-if="quota && current.status === 'failed' && project.role === 'analyst'" class="panel-note">
        恢复剩余 {{ current.total_steps - current.completed_steps }} 个决策预计使用 {{ resumeEstimate.toLocaleString('zh-CN') }} token。
        <span v-if="quota.remaining === 0">{{ quota.reserved ? '可用额度正被预留，结算后可再试。' : '体验额度已用尽。' }}</span>
        <span v-else-if="quota.remaining < resumeEstimate">剩余额度低于估算，恢复后可能再次停止。</span>
      </p>
      <button
        v-if="current.status === 'failed' && project.role === 'analyst'"
        :disabled="quota?.remaining === 0"
        @click="retry"
      >
        从检查点重试
      </button>
    </div>
    <p v-else-if="!runs.length && !current && !problem" class="empty">此项目尚无运行。</p>
    <nav v-if="current" class="run-views" aria-label="模拟视图">
      <button type="button" :aria-pressed="view === 'events'" @click="view = 'events'">双平台事件流</button>
      <button type="button" :aria-pressed="view === 'propagation'" :disabled="current.completed_steps === 0"
        @click="view = 'propagation'">逐轮传播图</button>
      <button type="button" :aria-pressed="view === 'replay'" :disabled="current.status !== 'completed'"
        @click="view = 'replay'">历史回放</button>
    </nav>
    <RoundPropagation
      v-if="current && view === 'propagation' && current.completed_steps > 0"
      :key="'graph' + current.run_id"
      :project-id="project.id"
      :run-id="current.run_id"
      :rounds="current.rounds"
      :progress="current.completed_steps"
    />
    <ReplayPanel
      v-if="view === 'replay' && current?.status === 'completed'"
      :key="current.run_id"
      :run-id="current.run_id"
      :project-id="project.id"
    />
    <EventFeed
      v-if="current && view === 'events'"
      v-model:round="eventRound"
      :project-id="project.id"
      :run-id="current.run_id"
      :progress="current.completed_steps"
      :rounds="current.rounds"
    />
  </section>
</template>
