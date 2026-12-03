<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, messageOf } from './api'
type Item = {
  id: string
  ordinal: number
  category: string
  platform: string
  round: number
  kind: string
  text: string
  parent_id: string | null
  memory_ids: string[]
}
type Replay = {
  environment: { question: string; announcement: string; rounds: number }
  events: Item[]
}
const props = defineProps<{ projectId: string; runId: string }>()
const result = ref<Replay | null>(null),
  position = ref(0),
  playing = ref(false),
  problem = ref('')
const selected = ref<Item | null>(null)
const active = computed(() => result.value?.events[position.value])
let timer: number | undefined
function stop() {
  window.clearInterval(timer)
  playing.value = false
}
function step(change: number) {
  position.value = Math.max(
    0,
    Math.min((result.value?.events.length || 1) - 1, position.value + change),
  )
  selected.value = null
}
function play() {
  if (playing.value) {
    stop()
    return
  }
  if (position.value === (result.value?.events.length || 0) - 1)
    position.value = 0
  playing.value = true
  timer = window.setInterval(() => {
    if (position.value + 1 >= (result.value?.events.length || 0)) stop()
    else step(1)
  }, 1000)
}
function inspect(id: string) {
  selected.value = result.value?.events.find((e) => e.id === id) || null
}
onMounted(async () => {
  try {
    result.value = await api<Replay>(
      '/projects/' + props.projectId + '/runs/' + props.runId + '/replay',
    )
  } catch (cause) {
    problem.value = messageOf(cause)
  }
})
onUnmounted(stop)
</script>
<template>
  <section class="replay-section">
    <h3>历史回放</h3>
    <p v-if="problem" class="error">{{ problem }}</p>
    <template v-if="result && active"
      ><details>
        <summary>本次运行的初始快照</summary>
        <p>{{ result.environment.question }}</p>
        <p>
          假设公告 · {{ result.environment.announcement }} · 每平台
          {{ result.environment.rounds }} 轮
        </p>
      </details>
      <div class="actions">
        <button :disabled="position === 0" @click="step(-1)">上一条</button
        ><button @click="play">{{ playing ? '暂停' : '顺序播放' }}</button
        ><button
          :disabled="position === result.events.length - 1"
          @click="step(1)"
        >
          下一条</button
        ><span>{{ position + 1 }} / {{ result.events.length }}</span>
      </div>
      <article class="event-card">
        <small
          >{{ active.platform === 'forum' ? '论坛' : '短帖' }} · 第
          {{ active.round }} 轮 · 模拟发言</small
        ><strong>{{ active.category }}</strong>
        <p>{{ active.text }}</p>
        <button v-if="active.parent_id" @click="inspect(active.parent_id)">
          查看原帖
        </button>
        <button v-for="id in active.memory_ids" :key="id" @click="inspect(id)">
          角色记忆 #{{ result.events.find((e) => e.id === id)?.ordinal }}
        </button>
      </article>
      <div v-if="selected" class="source-text">
        <b>已保存发言 #{{ selected.ordinal }} · {{ selected.category }}</b>
        <p>{{ selected.text }}</p>
      </div></template
    >
  </section>
</template>
