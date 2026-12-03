<script setup lang="ts">
import { ref, watch } from 'vue'
import { api, messageOf } from './api'
import type { Citation } from './workflow'

const props = defineProps<{
  projectId: string
  source: Citation
  label?: string
}>()
const text = ref('')
const problem = ref('')
let version = 0
watch(
  () => [props.projectId, props.source.id],
  async () => {
    const current = ++version
    text.value = ''
    problem.value = ''
    try {
      const hit = await api<{ text: string }>(
        '/projects/' +
          props.projectId +
          '/evidence/chunks/' +
          encodeURIComponent(props.source.id),
      )
      if (current === version) text.value = hit.text
    } catch (cause) {
      if (current === version) problem.value = messageOf(cause)
    }
  },
  { immediate: true },
)
</script>
<template>
  <aside class="source-text" aria-label="材料证据">
    <header>
      <strong>{{ label || '材料依据' }} · 第 {{ source.page }} 页</strong>
      <a
        :href="
          '/api/v1/projects/' +
          projectId +
          '/documents/' +
          source.document_id +
          '/pdf#page=' +
          source.page
        "
        target="_blank"
        rel="noopener"
        >{{ source.filename }} ↗</a
      >
    </header>
    <p v-if="problem" class="error">{{ problem }}</p>
    <p v-else>{{ text || '正在读取原文…' }}</p>
  </aside>
</template>
