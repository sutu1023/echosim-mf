<script setup lang="ts">
import { ref, watch } from 'vue'
import { api, messageOf } from './api'
const props = defineProps<{
  projectId: string
  runId: string
  progress: number
}>()
type EventItem = {
  id: string
  ordinal: number
  platform: string
  round: number
  category: string
  kind: string
  text: string
  parent_id: string | null
  memory_ids: string[]
}
const rows = ref<EventItem[]>([]),
  selected = ref<EventItem | null>(null),
  error = ref('')
const names: Record<string, string> = {
  post: '原创短帖',
  repost: '转发',
  comment: '评论',
  thread: '论坛主题',
  reply: '回复',
}
const platforms = [
  { id: 'shortpost', name: '短帖平台' },
  { id: 'forum', name: '论坛平台' },
]
let version = 0
let loadedRun = ''
watch(
  () => [props.runId, props.progress],
  async () => {
    const current = ++version
    if (loadedRun !== props.runId) {
      loadedRun = props.runId
      rows.value = []
      selected.value = null
    }
    const url =
      '/projects/' + props.projectId + '/runs/' + props.runId + '/events'
    try {
      const last = rows.value.at(-1)?.ordinal || 0
      const events = await api<EventItem[]>(url + '?after=' + last)
      if (current === version) {
        rows.value = rows.value.concat(events)
        error.value = ''
      }
    } catch (cause) {
      if (current === version) error.value = messageOf(cause)
    }
  },
  { immediate: true },
)
function inspect(id: string) {
  selected.value = rows.value.find((e) => e.id === id) || null
}
</script>
<template>
  <section class="event-panel">
    <div class="panel-title">
      <h3>双平台事件流</h3>
      <span class="pill">模拟发言</span>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <div class="event-columns">
      <section v-for="platform in platforms" :key="platform.id">
        <h4>{{ platform.name }}</h4>
        <p v-if="!rows.some((e) => e.platform === platform.id)" class="muted">
          等待首条发言。
        </p>
        <article
          v-for="event in rows.filter((e) => e.platform === platform.id)"
          :key="event.id"
          class="event-card"
        >
          <small
            >第 {{ event.round }} 轮 · {{ names[event.kind] }} · #{{
              event.ordinal
            }}</small
          ><strong>{{ event.category }}</strong>
          <p>{{ event.text }}</p>
          <button v-if="event.parent_id" @click="inspect(event.parent_id)">
            查看关联原帖
          </button>
        </article>
      </section>
    </div>
    <aside v-if="selected" class="source-text">
      <header>
        <strong
          >关联原帖 · {{ selected.category }} · 第
          {{ selected.round }} 轮</strong
        ><button @click="selected = null">关闭</button>
      </header>
      <p>{{ selected.text }}</p>
    </aside>
  </section>
</template>
