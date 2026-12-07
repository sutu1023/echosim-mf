<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, download, messageOf, type Project } from './api'
import ResearchReferences from './ResearchReferences.vue'
import { type AnalysisRun, type ReportStage, type Skill } from './research'
const emit = defineEmits<{ openDialogue: [] }>()
const props = defineProps<{ project: Project; run: AnalysisRun }>()
const base = '/projects/' + props.project.id
const uri = base + '/runs/' + props.run.run_id + '/report'
const data = ref<ReportStage | null>(null)
const sectionId = ref('')
const activeSection = computed(() => {
  const sections = data.value?.content?.sections || []
  return sections.find(section => section.id === sectionId.value) || sections[0]
})
const busy = ref(false)
const toggling = ref(false)
const problem = ref('')
const downloading = ref(false)
async function exportPdf() {
  const version = data.value?.version_id
  if (!version || downloading.value) return
  downloading.value = true
  problem.value = ''
  try {
    await download(
      uri + '/versions/' + encodeURIComponent(version) + '/pdf',
      'EchoSim-舆情研判-' + version.slice(0, 12) + '.pdf',
    )
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    downloading.value = false
  }
}
let timer: number | undefined
let revision = 0
function stop() {
  window.clearInterval(timer)
  timer = undefined
}
function poll() {
  if (timer === undefined) timer = window.setInterval(refresh, 900)
}
async function refresh() {
  const version = ++revision
  try {
    const result = await api<ReportStage>(uri)
    if (version !== revision) return
    data.value = result
    if (result.status === 'running') poll()
    else if (!busy.value) stop()
  } catch (cause) {
    if (version === revision) problem.value = messageOf(cause)
  }
}
async function generate() {
  problem.value = ''
  busy.value = true
  poll()
  try {
    await api<ReportStage>(uri, { method: 'POST' })
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    busy.value = false
    await refresh()
  }
}
async function toggle() {
  if (!data.value) return
  toggling.value = true
  problem.value = ''
  try {
    data.value.skill = await api<Skill>(base + '/skills/opinion-assessment', {
      method: 'PATCH',
      body: { enabled: !data.value.skill.enabled },
    })
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    toggling.value = false
  }
}
onMounted(refresh)
onUnmounted(() => {
  revision++
  stop()
})
</script>
<template>
  <div v-if="data" class="report-detail">
    <div class="analysis-toolbar">
      <div>
        <strong>{{ data.skill.name }} v{{ data.skill.version }}</strong
        ><small>{{ data.skill.enabled ? '技能已启用' : '技能已停用' }}</small>
      </div>
      <div v-if="project.role === 'analyst'" class="actions">
        <button
          :disabled="toggling || busy || data.status === 'running'"
          @click="toggle"
        >
          {{ data.skill.enabled ? '停用技能' : '启用技能' }}</button
        ><button
          class="primary"
          :disabled="
            busy ||
            data.status === 'running' ||
            !data.skill.enabled ||
            run.status !== 'completed'
          "
          @click="generate"
        >
          {{ data.content ? '重新生成报告' : '生成研判报告' }}
        </button>
      </div>
    </div>
    <p v-if="run.status !== 'completed'" class="muted">
      完成当前运行后可生成报告。
    </p>
    <p v-else-if="!data.skill.enabled" class="notice">舆情研判技能已停用。</p>
    <div
      v-if="data.status === 'running' || busy"
      class="analysis-progress"
      role="status"
    >
      <span
        >{{ data.progress?.phase || '正在启动取证' }} ·
        {{ data.progress?.completed || 0 }} / 3</span
      ><progress :value="data.progress?.completed || 0" max="3"></progress>
    </div>
    <p v-if="problem || data.status === 'failed'" class="error" role="alert">
      {{ problem || data.attempt?.error }}
    </p>
    <p v-if="!data.content && data.status === 'empty' && !busy" class="muted">
      本次运行还没有研判报告。
    </p>
    <article v-if="data.content" class="report-document">
      <div class="panel-title">
        <h3>{{ data.content.title }}</h3>
        <button
          v-if="data.version_id"
          :disabled="downloading"
          @click="exportPdf"
        >
          {{ downloading ? '正在导出…' : '导出 PDF' }}
        </button>
      </div>
      <p>{{ data.content.question }}</p>
      <small
        >{{ data.content.model }} · {{ data.content.skill.name }} v{{
          data.content.skill.version
        }}</small
      >
      <p v-if="data.status === 'failed'" class="notice">
        下方为最近一次成功生成的报告。
      </p>
      <label v-if="activeSection" class="chapter-selector">报告章节
        <select :value="activeSection.id" @change="sectionId = ($event.target as HTMLSelectElement).value">
          <option v-for="(part, i) in data.content.sections" :key="part.id" :value="part.id">{{ i + 1 }} / {{ data.content.sections.length }} · {{ part.title }}</option>
        </select>
      </label>
      <section v-if="activeSection" :key="data.version_id + activeSection.id" class="report-section">
        <h4>{{ activeSection.title }}</h4>
        <p>{{ activeSection.text }}</p>
        <ResearchReferences
          :project-id="project.id"
          :run-id="run.run_id"
          :references="activeSection.references"
        />
      </section>
    </article>
    <button
      v-if="data.content"
      class="report-dialogue-link"
      @click="emit('openDialogue')"
    >
      查看报告追问与对话
    </button>
    <details v-if="data.attempt" class="research-audit">
      <summary>
        {{
          data.content?.preloaded &&
          data.attempt.request_id === data.content.request_id
            ? '查看预置案例的技能与 MCP 取证记录'
            : '查看技能与 MCP 调用记录'
        }}
      </summary>
      <p>请求 {{ data.attempt.request_id }} · 运行 {{ run.run_id }}</p>
      <table v-if="data.trace.length">
        <thead>
          <tr>
            <th>协议 / 工具</th>
            <th>结果</th>
            <th>返回项</th>
            <th>耗时</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(entry, index) in data.trace" :key="index">
            <td>{{ entry.operation }} {{ entry.tool }}</td>
            <td>{{ entry.result }}</td>
            <td>{{ entry.item_count }}</td>
            <td>{{ entry.elapsed_ms }} ms</td>
          </tr>
        </tbody>
      </table>
      <small v-if="data.trace[0]"
        >MCP {{ data.trace[0].protocol_version }} · 工具服务 v{{
          data.trace[0].server_version
        }}</small
      >
    </details>
  </div>
  <p v-else-if="problem" class="error">{{ problem }}</p>
  <p v-else class="muted">正在读取报告…</p>
</template>
