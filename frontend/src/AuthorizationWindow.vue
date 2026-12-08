<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { api, ApiError, messageOf, roleName, type Role, type User } from './api'
import { signIntoDemo } from './firstPartySession'
import LoginForm from './LoginForm.vue'
import Brand from './Brand.vue'

type Approval = { redirect_uri: string; state: string; code_challenge: string; intent: Role | 'session' }
const approval = ref<Approval | null>(null)
const account = ref<User | null>(null)
const needsLogin = ref(false)
const problem = ref('')
const loading = ref(true)
const sent = ref(false)
let redirect = ''
let pagesOrigin = ''

function notify(message: object) {
  if (window.opener && pagesOrigin) window.opener.postMessage(message, pagesOrigin)
}
function cancel() {
  notify({ type: 'echosim:cancel', state: approval.value?.state })
  window.close()
}
async function receive(event: MessageEvent) {
  if (event.source !== window.opener || event.origin !== pagesOrigin) return
  const data = event.data
  if (sent.value && data?.type === 'echosim:received' && data.state === approval.value?.state) {
    window.close()
    return
  }
  if (approval.value) return
  if (data?.type !== 'echosim:authorize' || data.redirect_uri !== redirect ||
      !['session','analyst','reviewer'].includes(data.intent) ||
      typeof data.state !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(data.state) ||
      typeof data.code_challenge !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(data.code_challenge)) return
  approval.value = data
  try {
    if (data.intent === 'session') account.value = await api<User>('/auth/me')
  } catch (cause) {
    if (cause instanceof ApiError && cause.status === 401) needsLogin.value = true
    else problem.value = messageOf(cause)
  } finally { loading.value = false }
}
async function confirm(signedIn?: User) {
  const current = approval.value
  if (!current || loading.value || sent.value) return
  loading.value = true
  problem.value = ''
  try {
    const user = signedIn || (current.intent === 'session'
      ? account.value : (await signIntoDemo(current.intent)).user)
    if (!user) { needsLogin.value = true; return }
    const result = await api<{ code: string; state: string }>('/auth/workspace/authorize', {
      method: 'POST', body: {
        redirect_uri: redirect, state: current.state, code_challenge: current.code_challenge,
        code_challenge_method: 'S256', expected_user_id: user.id,
      },
    })
    sent.value = true
    notify({ type: 'echosim:authorized', code: result.code, state: result.state })
  } catch (cause) {
    problem.value = messageOf(cause)
    if (cause instanceof ApiError && [401, 409].includes(cause.status)) {
      account.value = null
      needsLogin.value = true
    }
  } finally { loading.value = false }
}
onMounted(async () => {
  window.addEventListener('message', receive)
  try {
    if (!window.opener) throw new Error('请从 EchoSim 工作台打开授权窗口。')
    const config = await api<{ redirect_uri: string }>('/auth/workspace/config')
    redirect = config.redirect_uri
    pagesOrigin = new URL(redirect).origin
    notify({ type: 'echosim:ready' })
  } catch (cause) { problem.value = messageOf(cause); loading.value = false }
})
onUnmounted(() => window.removeEventListener('message', receive))
</script>
<template>
  <div v-if="needsLogin && !sent">
    <div class="auth-window-bar">
      <span>登录后授权当前 EchoSim 工作台标签</span>
      <button @click="cancel">取消授权</button>
    </div>
    <LoginForm authorization @signed-in="confirm" />
    <p v-if="problem" class="error" role="alert">{{ problem }}</p>
  </div>
  <main v-else class="auth-window">
    <section>
      <Brand />
      <h1>授权工作台</h1>
      <p v-if="sent" role="status">授权已确认，正在返回工作台…</p>
      <p v-else-if="loading" role="status">正在连接工作台…</p>
      <p v-else-if="account">使用 {{ account.display_name }}（{{ roleName(account.role) }}）访问已授权的项目。</p>
      <p v-else-if="approval && approval.intent !== 'session'">以{{ roleName(approval.intent) }}身份进入本浏览器的武大体验案例。</p>
      <p v-if="problem" class="error" role="alert">{{ problem }}</p>
      <div class="actions">
        <button class="primary" :disabled="loading || sent || !approval" @click="confirm()">授权并返回工作台</button>
        <button @click="cancel">取消授权</button>
      </div>
    </section>
  </main>
</template>
<style scoped>
.auth-window { min-height: 100svh; display: grid; place-items: center; padding: 1rem; }
.auth-window section { width: min(100%, 30rem); padding: 1.8rem; border: 1px solid #d4e0d6; border-radius: 1rem; background: white; }
.auth-window h1 { margin: 1.25rem 0 .65rem; font-size: 1.65rem; }
.auth-window p { margin: .65rem 0 1.3rem; line-height: 1.65; }
.auth-window-bar { display: flex; justify-content: space-between; align-items: center; padding: .6rem 1rem; background: #e9f1e7; }
</style>
