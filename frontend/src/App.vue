<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { api, ApiError, messageOf, type User } from './api'
import LoginForm from './LoginForm.vue'
import Workspace from './Workspace.vue'

const user = ref<User | null>(null)
const loading = ref(true)
const error = ref('')
async function restore() {
  loading.value = true
  error.value = ''
  try {
    user.value = await api<User>('/auth/me')
  } catch (cause) {
    if (!(cause instanceof ApiError && cause.status === 401))
      error.value = messageOf(cause)
  } finally {
    loading.value = false
  }
}
function endSession() {
  user.value = null
  location.hash = '/'
}
onMounted(() => {
  window.addEventListener('session-expired', endSession)
  restore()
})
onUnmounted(() => window.removeEventListener('session-expired', endSession))
</script>

<template>
  <main v-if="loading || error" class="connection">
    <p v-if="loading" role="status">正在连接工作区…</p>
    <template v-else
      ><p class="error" role="alert">{{ error }}</p>
      <button @click="restore">重新连接</button></template
    >
  </main>
  <Workspace v-else-if="user" :user="user" @signed-out="endSession" />
  <LoginForm v-else @signed-in="user = $event" />
</template>
