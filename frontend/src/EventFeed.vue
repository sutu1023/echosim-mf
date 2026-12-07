<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, messageOf } from './api'
import { platformName } from './research'
const props = defineProps<{
  projectId: string
  runId: string
  progress: number
  rounds: number
}>()
const round = defineModel<number>('round', { required: true })
type EventItem = {
  id: string
  run_id: string
  ordinal: number
  platform: string
  round: number
  category: string
  kind: string
  text: string
  parent_id: string | null
  memory_ids: string[]
}
const rows = ref<EventItem[]>([])
const error = ref('')
const eventUrl = computed(() => '/projects/' + props.projectId + '/runs/' + props.runId + '/events')
const dialog = ref<HTMLDialogElement | null>(null)
const selected = ref<EventItem | null>(null)
const requestedFrom = ref<EventItem | null>(null)
const parentError = ref('')
let trigger: HTMLElement | null = null
let parentRequest = 0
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
const streams = computed(() => platforms.map(platform => ({
  ...platform,
  events: rows.value.filter(e => e.round === round.value && e.platform === platform.id),
})))
let version = 0
watch(
  [eventUrl, () => props.progress],
  async ([url], [previousUrl]) => {
    const current = ++version
    if (url !== previousUrl) {
      dismiss(false)
      rows.value = []
      error.value = ''
    }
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
async function openParent(child: EventItem, opener?: HTMLElement) {
  const id = child.parent_id
  if (!id || !dialog.value) return
  const revision = ++parentRequest
  requestedFrom.value = child
  selected.value = null
  parentError.value = ''
  if (opener) trigger = opener
  if (!dialog.value.open) dialog.value.showModal()
  try {
    const parent = rows.value.find((e) => e.id === id)
      ?? await api<EventItem>(eventUrl.value + '/' + encodeURIComponent(id))
    if (revision !== parentRequest) return
    if (parent.id !== id || parent.run_id !== props.runId ||
        parent.platform !== child.platform || !(parent.ordinal < child.ordinal)) {
      throw new Error('无法核对本次运行中该发言的关联原帖。')
    }
    selected.value = parent
  } catch (cause) {
    if (revision === parentRequest) parentError.value = messageOf(cause)
  }
}
function dismiss(restoreFocus = true) {
  parentRequest++
  if (dialog.value?.open) dialog.value.close()
  if (restoreFocus && trigger?.isConnected) trigger.focus({ preventScroll: true })
  trigger = null
  selected.value = null
  requestedFrom.value = null
  parentError.value = ''
}
onBeforeUnmount(() => dismiss(false))
</script>
<template>
  <section class="event-panel">
    <div class="event-heading">
      <div class="panel-title">
        <h3>双平台事件流</h3>
        <span class="pill">模拟发言</span>
      </div>
      <div class="event-round">
        <label>事件轮次<select v-model.number="round">
          <option v-for="n in rounds" :key="n" :value="n">第 {{ n }} 轮</option>
        </select></label>
        <button type="button" :disabled="round <= 1" @click="round--">上一轮</button>
        <button type="button" :disabled="round >= rounds" @click="round++">下一轮</button>
      </div>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <div class="event-columns">
      <section v-for="platform in streams" :key="platform.id">
        <h4>{{ platform.name }} <small>{{ platform.events.length }} 条</small></h4>
        <p v-if="!platform.events.length" class="muted">
          本轮暂无已提交的发言。
        </p>
        <article
          v-for="event in platform.events"
          :key="event.id"
          class="event-card"
        >
          <small
            >第 {{ event.round }} 轮 · {{ names[event.kind] }} · #{{
              event.ordinal
            }}</small
          ><strong>{{ event.category }}</strong>
          <p>{{ event.text }}</p>
          <button v-if="event.parent_id" @click="openParent(event, $event.currentTarget as HTMLElement)">
            查看关联原帖
          </button>
        </article>
      </section>
    </div>
    <dialog ref="dialog" class="parent-dialog" aria-labelledby="parent-title" @cancel.prevent="dismiss()">
      <header>
        <h3 id="parent-title">关联原帖</h3>
        <button type="button" autofocus @click="dismiss()">关闭</button>
      </header>
      <template v-if="selected">
        <p class="parent-meta">模拟发言 · {{ platformName(selected.platform) }} · 第 {{ selected.round }} 轮 · #{{ selected.ordinal }}</p>
        <strong>{{ selected.category }} · {{ names[selected.kind] }}</strong>
        <p class="parent-body">{{ selected.text }}</p>
        <button v-if="selected.parent_id" @click="openParent(selected)">查看关联原帖</button>
      </template>
      <template v-else-if="parentError && requestedFrom">
        <p class="error" role="alert">{{ parentError }}</p>
        <button @click="openParent(requestedFrom)">重试</button>
      </template>
      <p v-else role="status">正在读取关联原帖…</p>
    </dialog>
  </section>
</template>
