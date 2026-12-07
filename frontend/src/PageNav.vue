<script setup lang="ts">
defineProps<{ pages: number; label: string }>()
const page = defineModel<number>({ required: true })
</script>
<template>
  <nav v-if="pages > 1" class="page-nav" :aria-label="label + '分页'">
    <button type="button" :disabled="page <= 1" @click="page--">上一页</button>
    <label>
      <span class="visually-hidden">{{ label }}页码</span>
      <select v-model.number="page">
        <option v-for="n in pages" :key="n" :value="n">第 {{ n }} / {{ pages }} 页</option>
      </select>
    </label>
    <button type="button" :disabled="page >= pages" @click="page++">下一页</button>
  </nav>
</template>
