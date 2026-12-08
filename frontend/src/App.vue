<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { api, ApiError, messageOf, type User } from './api'
import { pagesBuild, clearSession, tabSession } from './pagesRuntime'
import { bindNavigation, forgetNavigation } from './navigation'
import LoginForm from './LoginForm.vue'
import PagesLogin from './PagesLogin.vue'
import Workspace from './Workspace.vue'

const user = ref<User | null>(null)
const loading = ref(true)
const error = ref('')

function signedIn(identity: User, newLogin = true) {
  bindNavigation(identity, newLogin)
  user.value = identity
}
function endSession(keepShare = false) {
  user.value = null
  if (pagesBuild) {
    clearSession()
    forgetNavigation(keepShare)
  } else {
    location.hash = '/'
  }
}
function expired() { endSession(true) }
async function restore() {
  loading.value = true
  error.value = ''
  try {
    if (!pagesBuild || tabSession()) signedIn(await api<User>('/auth/me'), false)
  } catch (cause) {
    if (cause instanceof ApiError && cause.status === 401) {
      if (pagesBuild) endSession(true)
    } else error.value = messageOf(cause)
  } finally { loading.value = false }
}
onMounted(() => {
  window.addEventListener('session-expired', expired)
  restore()
})
onUnmounted(() => window.removeEventListener('session-expired', expired))
</script>
<template>
  <main v-if="loading || error" class="connection">
    <p v-if="loading" role="status">正在连接工作区…</p>
    <template v-else>
      <p class="error" role="alert">{{ error }}</p>
      <button @click="restore">重新连接</button>
    </template>
  </main>
  <Workspace v-else-if="user" :key="user.id" :user="user" @signed-out="endSession()" />
  <PagesLogin v-else-if="pagesBuild" @signed-in="signedIn" />
  <LoginForm v-else @signed-in="signedIn" />
</template>
