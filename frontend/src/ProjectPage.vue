<script setup lang="ts">
import EvidencePanel from './EvidencePanel.vue'
import GraphPanel from './GraphPanel.vue'
import CastPanel from './CastPanel.vue'
import RunPanel from './RunPanel.vue'
import AnalysisPanel from './AnalysisPanel.vue'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import ShareLink from './ShareLink.vue'
import { currentTarget, follow, navigate } from './navigation'
import { pagesBuild, workspaceRoot } from './pagesRuntime'
import { home, type StageName } from './routeTarget'
import { api, messageOf, roleName, type Project } from './api'

const props = defineProps<{ project: Project; initialRun?: string }>()
const emit = defineEmits<{ changed: [project: Project] }>()
const legacyStage = ref<StageName>(props.initialRun ? 'run' : 'evidence')
const active = computed<StageName>({
  get: () => pagesBuild ? currentTarget.value.stage : legacyStage.value,
  set: (stage) => {
    if (pagesBuild) navigate({ ...currentTarget.value, stage })
    else legacyStage.value = stage
  },
})
const steps: { id: StageName; label: string }[] = [
  { id: 'evidence', label: '材料来源' },
  { id: 'graph', label: '图谱构建' },
  { id: 'cast', label: '环境搭建' },
  { id: 'run', label: '开始模拟' },
  { id: 'analysis', label: '研判报告' },
  { id: 'dialogue', label: '深度互动' },
]
const editing = ref(false)
const name = ref('')
const reviewer = ref('')
const sharing = ref(false)
const busy = ref(false)
const problem = ref('')
const notice = ref('')
const quota = ref(props.project.demo_token_quota)
const pendingWrites = ref(0)
let quotaRevision = 0

async function refreshQuota() {
  const id = props.project.id
  if (!props.project.demo_run_id) return
  const revision = ++quotaRevision
  try {
    const detail = await api<Project>('/projects/' + id)
    if (revision === quotaRevision && props.project.id === id) quota.value = detail.demo_token_quota
  } catch {
    // Keep the last balance until the next operation, tab focus, or stage change.
  }
}
function projectWritten(event: Event) {
  const { projectId, started } = (event as CustomEvent<{ projectId: string; started: boolean }>).detail
  if (projectId !== props.project.id || !props.project.demo_run_id) return
  pendingWrites.value = Math.max(0, pendingWrites.value + (started ? 1 : -1))
  if (!started) refreshQuota()
}
watch(() => props.project, (project) => { quota.value = project.demo_token_quota })
watch(active, refreshQuota)
watch(() => pendingWrites.value > 0 || (quota.value?.reserved ?? 0) > 0, (waiting, _, cleanup) => {
  if (waiting) {
    const timer = window.setInterval(refreshQuota, 2000)
    cleanup(() => window.clearInterval(timer))
  }
}, { immediate: true })
onMounted(() => {
  window.addEventListener('focus', refreshQuota)
  window.addEventListener('project-write', projectWritten)
})
onUnmounted(() => {
  quotaRevision++
  window.removeEventListener('focus', refreshQuota)
  window.removeEventListener('project-write', projectWritten)
})

watch(
  () => props.project.id,
  () => {
    quotaRevision++
    pendingWrites.value = 0
    editing.value = false
    sharing.value = false
    problem.value = ''
    notice.value = ''
  },
)

function toggleNameEditor() {
  name.value = props.project.name
  editing.value = !editing.value
  sharing.value = false
  problem.value = ''
}

function toggleSharing() {
  sharing.value = !sharing.value
  editing.value = false
  problem.value = ''
}

async function saveName() {
  problem.value = ''
  busy.value = true
  try {
    const updated = await api<Project>('/projects/' + props.project.id, {
      method: 'PATCH',
      body: { name: name.value },
    })
    emit('changed', updated)
    editing.value = false
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}

async function share() {
  problem.value = ''
  notice.value = ''
  busy.value = true
  try {
    const shared = await api<{ display_name: string }>(
      '/projects/' + props.project.id + '/reviewers',
      {
        method: 'POST',
        body: { username: reviewer.value },
      },
    )
    notice.value = '已向 ' + shared.display_name + ' 授予只读权限。'
    reviewer.value = ''
    sharing.value = false
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <article class="project-detail" :class="{ 'project-run': active === 'run' }">
    <div class="project-links">
      <a class="back" :href="pagesBuild ? workspaceRoot : '#/'" @click="follow($event, home)">← 所有项目</a>
      <ShareLink v-if="pagesBuild" :project-id="project.id" />
    </div>
    <header class="section-heading">
      <div>
        <span class="pill">{{ roleName(project.role) }}</span>
        <h1>{{ project.name }}</h1>
      </div>
      <div v-if="project.role === 'analyst'" class="actions">
        <button @click="toggleNameEditor">修改名称</button>
        <button v-if="!project.demo_run_id" @click="toggleSharing">
          授权复核员
        </button>
      </div>
    </header>
    <form v-if="editing" class="inline-form" @submit.prevent="saveName">
      <label
        >项目名称<input v-model.trim="name" maxlength="80" required
      /></label>
      <button class="primary" :disabled="busy">保存名称</button>
    </form>
    <form v-if="sharing" class="inline-form" @submit.prevent="share">
      <label
        >复核员账号<input v-model.trim="reviewer" required maxlength="80"
      /></label>
      <button class="primary" :disabled="busy">授予只读权限</button>
    </form>
    <p v-if="problem" class="error" role="alert">{{ problem }}</p>
    <p v-if="notice" class="notice" role="status">{{ notice }}</p>
    <div class="project-info">
      <span>创建时间</span
      ><time>{{ new Date(project.created_at).toLocaleString('zh-CN') }}</time>
    </div>
    <p v-if="quota" class="quota-summary" role="status">
      <strong>体验模型额度</strong>
      <span>剩余 {{ quota.remaining.toLocaleString('zh-CN') }} / {{ quota.limit.toLocaleString('zh-CN') }} token</span>
      <span>{{ Number.isSafeInteger(quota.used) ? '已用 ' + quota.used.toLocaleString('zh-CN') : '已用超过体验总额' }} · 预留 {{ quota.reserved.toLocaleString('zh-CN') }}</span>
    </p>
    <nav class="workflow-tabs" aria-label="项目流程">
      <button
        v-for="step in steps"
        :key="step.id"
        :class="{ current: active === step.id }"
        :aria-current="active === step.id ? 'step' : undefined"
        @click="active = step.id"
      >
        {{ step.label }}
      </button>
    </nav>
    <EvidencePanel
      v-if="active === 'evidence'"
      :key="project.id"
      :project="project"
    />
    <GraphPanel
      v-if="active === 'graph'"
      :key="project.id"
      :project="project"
    />
    <CastPanel v-if="active === 'cast'" :key="project.id" :project="project" />
    <RunPanel
      v-if="active === 'run'"
      :key="project.id"
      :project="project"
      :initial-run="initialRun"
      :quota="quota"
      @run-progress="refreshQuota"
    />
    <AnalysisPanel
      @open-dialogue="active = 'dialogue'"
      v-if="active === 'analysis' || active === 'dialogue'"
      :view="active"
      :initial-run="pagesBuild ? initialRun : undefined"
      :key="project.id"
      :project="project"
    />
  </article>
</template>
<style scoped>
.project-links { display: flex; align-items: center; justify-content: space-between; gap: .6rem; }
.quota-summary { display: flex; flex-wrap: wrap; align-items: baseline; gap: .25rem .75rem; margin: .65rem 0; font-size: .875rem; }
</style>
