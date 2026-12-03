<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, messageOf, type Project } from './api'
import ReportDetail from './ReportDetail.vue'
import DialoguePanel from './DialoguePanel.vue'
import type { AnalysisRun } from './research'
const emit = defineEmits<{ openDialogue: [] }>()
const props = defineProps<{ project: Project; view: 'analysis' | 'dialogue' }>()
const runs = ref<AnalysisRun[]>([])
const selected = ref('')
const loaded = ref(false)
const problem = ref('')
const run = computed(() =>
  runs.value.find((item) => item.run_id === selected.value),
)
onMounted(async () => {
  try {
    runs.value = await api<AnalysisRun[]>(
      '/projects/' + props.project.id + '/runs',
    )
    selected.value =
      (runs.value.find((item) => item.status === 'completed') || runs.value[0])
        ?.run_id || ''
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    loaded.value = true
  }
})
</script>
<template>
  <section class="analysis-panel">
    <div class="panel-title">
      <h2>{{ view === 'dialogue' ? '深度互动' : '研判报告' }}</h2>
    </div>
    <p v-if="problem" class="error" role="alert">{{ problem }}</p>
    <label v-if="runs.length"
      >选择分析运行<select v-model="selected">
        <option v-for="item in runs" :key="item.run_id" :value="item.run_id">
          {{ item.rounds }} 轮 ·
          {{ item.status === 'completed' ? '已完成' : '未完成' }} ·
          {{ new Date(item.created_at).toLocaleString('zh-CN') }} ·
          {{ item.run_id.slice(0, 8) }}
        </option>
      </select></label
    >
    <p v-else-if="loaded && !problem" class="muted">
      项目尚无运行。请先从“开始模拟”创建推演。
    </p>
    <DialoguePanel
      v-if="run && view === 'dialogue'"
      :key="run.run_id"
      :project="project"
      :run="run"
    />
    <ReportDetail
      @open-dialogue="emit('openDialogue')"
      v-else-if="run"
      :key="run.run_id"
      :project="project"
      :run="run"
    />
  </section>
</template>
