<script setup lang="ts">
import { onMounted, ref } from 'vue'

const status = ref('正在连接服务')

async function checkHealth() {
  try {
    const response = await fetch('/health')
    status.value = response.ok ? '服务已连接' : '存储暂不可用'
  } catch {
    status.value = '暂时无法连接'
  }
}

onMounted(checkHealth)
</script>

<template>
  <main class="welcome">
    <div class="brand">
      <i aria-hidden="true"></i>
      EchoSim
    </div>
    <section>
      <h1>舆情推演工作台</h1>
      <p>从背景材料到群体回应，逐步检查一场假设公告如何传播。</p>
      <p class="status" role="status">{{ status }}</p>
    </section>
  </main>
</template>
