<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, messageOf, type Project } from './api'
import ResearchReferences from './ResearchReferences.vue'
import PageNav from './PageNav.vue'
import { usePagination } from './pagination'
import type { AnalysisRun, Reference, Skill } from './research'

type Kind = 'report' | 'interview' | 'survey'
type Role = { id: string; category: string; identity: string }
type Answer = {
  id: string
  role_id: string | null
  label: string
  status: 'pending' | 'answered' | 'insufficient' | 'failed'
  text: string
  references: Reference[]
  error_code: string | null
}
type Dialogue = {
  id: string
  kind: Kind
  question: string
  model: string
  skill_version: string
  created_at: string
  answers: Answer[]
}
type History = {
  roles: Role[]
  skill: Skill
  report_version: string | null
  items: Dialogue[]
}

const props = defineProps<{ project: Project; run: AnalysisRun }>()
const uri =
  '/projects/' + props.project.id + '/runs/' + props.run.run_id + '/dialogue'
const history = ref<History | null>(null)
const { page, pages, visible: visibleHistory } = usePagination(computed(() => history.value?.items || []), 5)
const mode = ref<Kind>('report')
const question = ref('')
const one = ref('')
const many = ref<string[]>([])
const submitting = ref(false)
const problem = ref('')
const labels: Record<Kind, string> = {
  report: '报告追问',
  interview: '单人访谈',
  survey: '多人调查',
}
const statuses: Record<Answer['status'], string> = {
  pending: '正在回答',
  answered: '有据回答',
  insufficient: '依据不足',
  failed: '回答失败',
}
const targets = computed(() =>
  mode.value === 'survey'
    ? many.value
    : mode.value === 'interview' && one.value
      ? [one.value]
      : [],
)
const valid = computed(() =>
  Boolean(
    question.value.trim() &&
    history.value?.skill.enabled &&
    props.run.status === 'completed' &&
    (mode.value === 'report'
      ? history.value.report_version
      : mode.value === 'interview'
        ? targets.value.length === 1
        : targets.value.length >= 2),
  ),
)
let revision = 0,
  timer: number | undefined,
  mounted = true
async function load() {
  const version = ++revision
  try {
    const data = await api<History>(uri)
    if (version !== revision || !mounted) return
    if (!history.value) {
      if (!data.report_version) mode.value = 'interview'
      one.value = data.roles[0]?.id || ''
    }
    history.value = data
    const pending = data.items.some((entry) =>
      entry.answers.some((answer) => answer.status === 'pending'),
    )
    if ((pending || submitting.value) && timer === undefined)
      timer = window.setInterval(load, 1200)
    else if (!pending && !submitting.value) {
      window.clearInterval(timer)
      timer = undefined
    }
  } catch (cause) {
    if (version === revision && mounted) problem.value = messageOf(cause)
  }
}
async function submit() {
  if (!valid.value || submitting.value) return
  submitting.value = true
  problem.value = ''
  if (timer === undefined) timer = window.setInterval(load, 1200)
  try {
    await api<Dialogue>(uri, {
      method: 'POST',
      body: {
        kind: mode.value,
        question: question.value.trim(),
        role_ids: targets.value,
      },
    })
    question.value = ''
    page.value = 1
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    submitting.value = false
    if (mounted) await load()
  }
}
onMounted(load)
onUnmounted(() => {
  mounted = false
  revision++
  window.clearInterval(timer)
})
</script>
<template>
  <section v-if="history" class="dialogue-space">
    <form
      v-if="project.role === 'analyst' && run.status === 'completed'"
      class="dialogue-form"
      @submit.prevent="submit"
    >
      <fieldset class="dialogue-modes" :disabled="submitting">
        <legend>提问方式</legend>
        <label v-for="(name, key) in labels" :key="key"
          ><input
            v-model="mode"
            type="radio"
            name="dialogueMode"
            :value="key"
          />{{ name }}</label
        >
      </fieldset>
      <label v-if="mode === 'interview'"
        >受访角色<select v-model="one" :disabled="submitting">
          <option v-for="role in history.roles" :key="role.id" :value="role.id">
            {{ role.category }} · {{ role.identity }}
          </option>
        </select></label
      >
      <fieldset
        v-if="mode === 'survey'"
        class="dialogue-targets"
        :disabled="submitting"
      >
        <legend>选择至少两名受访角色</legend>
        <label v-for="role in history.roles" :key="role.id"
          ><input type="checkbox" v-model="many" :value="role.id" />{{
            role.category
          }}</label
        >
      </fieldset>
      <label
        >你的问题<textarea
          v-model="question"
          :disabled="submitting"
          rows="3"
          maxlength="500"
          required
        ></textarea>
      </label>
      <p v-if="!history.skill.enabled" class="notice">
        舆情研判技能已停用，可在“研判报告”中启用。
      </p>
      <p
        v-else-if="mode === 'report' && !history.report_version"
        class="notice"
      >
        请先生成本次运行的研判报告。
      </p>
      <div class="actions">
        <button class="primary" :disabled="!valid || submitting">
          {{ submitting ? '正在取证与回答…' : '发送问题' }}</button
        ><small>舆情研判 v{{ history.skill.version }}</small>
      </div>
    </form>
    <p v-if="run.status !== 'completed'" class="muted">
      完成推演后可开始对话。
    </p>
    <p v-if="problem" class="error" role="alert">{{ problem }}</p>
    <h3>对话记录（{{ history.items.length }}）</h3>
    <p v-if="!history.items.length" class="muted">本次运行还没有对话。</p>
    <PageNav v-model="page" :pages="pages" label="对话" />
    <article v-for="item in visibleHistory" :key="item.id" class="dialogue-item">
      <header>
        <span class="pill">{{ labels[item.kind] }}</span
        ><time>{{ new Date(item.created_at).toLocaleString('zh-CN') }}</time>
      </header>
      <h4>{{ item.question }}</h4>
      <div
        v-for="answer in item.answers"
        :key="answer.id"
        class="dialogue-answer"
      >
        <strong>{{ answer.label }}</strong
        ><small
          >{{ answer.role_id ? '模拟角色' : '报告分析' }} ·
          {{ statuses[answer.status] }}</small
        >
        <p :class="{ error: answer.status === 'failed' }">
          {{ answer.text || '正在读取材料与模拟发言…' }}
        </p>
        <ResearchReferences
          :project-id="project.id"
          :run-id="run.run_id"
          :references="answer.references"
        />
      </div>
      <footer>{{ item.model }} · 舆情研判 v{{ item.skill_version }}</footer>
    </article>
  </section>
  <p v-else-if="problem" class="error">{{ problem }}</p>
  <p v-else class="muted">正在读取对话…</p>
</template>
