<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { messageOf, request } from './api'
import { pagesBuild } from './pagesRuntime'

const props = defineProps<{ projectId: string; documentId: string; filename: string; page: number }>()
const path = computed(() => '/projects/' + encodeURIComponent(props.projectId) +
  '/documents/' + encodeURIComponent(props.documentId) + '/pdf')
const dialog = ref<HTMLDialogElement | null>(null)
const blob = ref('')
const problem = ref('')
let reading = 0

function release() {
  reading++
  if (blob.value) URL.revokeObjectURL(blob.value)
  blob.value = ''
  problem.value = ''
}
async function open() {
  release()
  const current = reading
  if (!dialog.value?.open) dialog.value?.showModal()
  try {
    const response = await request(path.value)
    const file = await response.blob()
    if (current === reading) blob.value = URL.createObjectURL(file)
  } catch (cause) {
    if (current === reading) problem.value = messageOf(cause)
  }
}
function close() { dialog.value?.close() }
watch([path, () => props.page], () => { close(); release() })
onUnmounted(release)
</script>
<template>
  <a v-if="!pagesBuild" :href="'/api/v1' + path + '#page=' + page" target="_blank" rel="noopener"><slot /></a>
  <template v-else>
    <button type="button" class="text-action" @click="open"><slot /></button>
    <dialog ref="dialog" aria-label="材料原始 PDF" class="pdf-viewer" @close="release">
      <header>
        <strong>{{ filename }} · 第 {{ page }} 页</strong>
        <a v-if="blob" :href="blob" :download="filename">下载原始 PDF</a>
        <button type="button" @click="close">关闭预览</button>
      </header>
      <p v-if="problem" class="error" role="alert">{{ problem }} <button @click="open">重新读取</button></p>
      <iframe v-else-if="blob" :src="blob + '#page=' + page" :title="'材料 PDF · 第 ' + page + ' 页'" />
      <p v-else role="status">正在读取材料 PDF…</p>
    </dialog>
  </template>
</template>
<style scoped>
.pdf-viewer { width: min(64rem, 94vw); max-height: 90dvh; border: 1px solid #bdcebd; border-radius: .8rem; padding: .8rem; }
.pdf-viewer::backdrop { background: #112b1dcc; }
.pdf-viewer header { display: flex; align-items: center; flex-wrap: wrap; gap: .6rem; margin-bottom: .6rem; }
.pdf-viewer header strong { flex: 1; }
.pdf-viewer iframe { display: block; width: 100%; height: 73dvh; border: 0; }
</style>
