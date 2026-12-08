<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { workspaceRoot } from './pagesRuntime'
import { shareFragment } from './routeTarget'

const props = defineProps<{ projectId: string; runId?: string }>()
const href = computed(() => workspaceRoot + shareFragment(props.projectId, props.runId))
const copied = ref(false)
const manual = ref(false)
watch(href, () => { copied.value = false; manual.value = false })

async function copy() {
  const value = href.value
  try {
    await navigator.clipboard.writeText(value)
    if (href.value === value) { copied.value = true; manual.value = false }
  } catch {
    if (href.value === value) manual.value = true
  }
}
</script>
<template>
  <span class="share-link">
    <button type="button" @click="copy">{{ runId ? '复制运行链接' : '复制项目链接' }}</button>
    <small v-if="copied" role="status">已复制</small>
    <input v-if="manual" aria-label="可手动复制的分享链接" readonly :value="href"
      @focus="($event.target as HTMLInputElement).select()" />
  </span>
</template>
<style scoped>
.share-link { display: inline-flex; flex-wrap: wrap; align-items: center; gap: .4rem; }
.share-link button { min-height: 1.8rem; padding: .2rem .55rem; font-size: .78rem; }
.share-link input { width: min(18rem, 100%); font-size: .82rem; }
</style>
