<script setup lang="ts">
import { ref } from 'vue'
import { api, messageOf } from './api'
import SourceDetail from './SourceDetail.vue'
import { platformName, type Reference, type EventRef } from './research'

const props = defineProps<{
  projectId: string
  runId: string
  references: Reference[]
}>()
const chosen = ref<Reference | null>(null)
const event = ref<(EventRef & { text: string }) | null>(null)
const problem = ref('')
let revision = 0
async function open(ref: Reference) {
  const version = ++revision
  chosen.value = ref
  event.value = null
  problem.value = ''
  if (ref.kind === 'event') {
    try {
      const data = await api<EventRef & { text: string }>(
        '/projects/' +
          props.projectId +
          '/runs/' +
          props.runId +
          '/events/' +
          encodeURIComponent(ref.id),
      )
      if (version === revision) event.value = data
    } catch (cause) {
      if (version === revision) problem.value = messageOf(cause)
    }
  }
}
function close() {
  revision++
  chosen.value = null
  event.value = null
  problem.value = ''
}
</script>
<template>
  <div v-if="references.length" class="research-links">
    <button v-for="item in references" :key="item.id" @click="open(item)">
      {{
        item.kind === 'material'
          ? '材料 · 第 ' + item.page + ' 页'
          : '模拟发言 #' + item.ordinal + ' · ' + platformName(item.platform)
      }}{{ item.alias ? ' · ' + item.alias : '' }}
    </button>
  </div>
  <aside v-if="chosen" class="research-source">
    <button class="text-action" @click="close">收起引用</button>
    <SourceDetail
      v-if="chosen.kind === 'material'"
      :project-id="projectId"
      :source="chosen"
    />
    <div v-else class="source-text">
      <header>
        <strong
          >模拟发言 #{{ chosen.ordinal }} ·
          {{ platformName(chosen.platform) }} · 第 {{ chosen.round }} 轮</strong
        >
      </header>
      <b>{{ chosen.category }}</b>
      <p v-if="problem" class="error">{{ problem }}</p>
      <p v-else>{{ event?.text || '正在读取发言…' }}</p>
    </div>
  </aside>
</template>
