<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, messageOf, type Role, type User } from './api'
import Brand from './Brand.vue'

const emit = defineEmits<{ signedIn: [user: User] }>()
const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)
const preparing = ref<Role | null>(null)
let binding: Promise<boolean>
function bind() {
  const request = () => api('/auth/demo/visitor', { method: 'POST' })
  return navigator.locks
    ? navigator.locks.request('echosim-demo-visitor', request)
    : request()
}
onMounted(() => {
  binding = bind().then(
    () => true,
    () => false,
  )
})
async function enterDemo(role: Role) {
  if (busy.value) return
  busy.value = true
  preparing.value = role
  error.value = ''
  try {
    if (!(await binding)) await bind()
    const signIn = () =>
      api<{ user: User; project_id: string; run_id: string }>('/auth/demo', {
        method: 'POST',
        body: { role },
      })
    const result = navigator.locks
      ? await navigator.locks.request('echosim-demo-login', signIn)
      : await signIn()
    location.hash = '/projects/' + result.project_id + '/runs/' + result.run_id
    emit('signedIn', result.user)
  } catch (cause) {
    error.value = messageOf(cause)
  } finally {
    busy.value = false
    preparing.value = null
  }
}

async function login() {
  busy.value = true
  error.value = ''
  try {
    const user = await api<User>('/auth/login', {
      method: 'POST',
      body: { username: username.value, password: password.value },
    })
    password.value = ''
    emit('signedIn', user)
  } catch (cause) {
    error.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="login-layout">
    <section class="login-story">
      <Brand />
      <div class="story-content">
        <div class="signal-visual" aria-hidden="true">
          <i></i><i></i><i></i><i></i><i></i><b></b>
        </div>
        <h1>舆情推演<br />工作台</h1>
        <p>从一份背景材料出发，观察假设公告如何在不同群体之间传播。</p>
      </div>
      <p class="story-case">武汉大学品牌声誉案例</p>
    </section>
    <section class="login-panel">
      <form class="login-form" @submit.prevent="login">
        <h2>登录工作区</h2>
        <p>使用分析员或复核员账号访问项目。</p>
        <label
          >账号<input
            v-model.trim="username"
            autocomplete="username"
            required
            maxlength="80"
        /></label>
        <label
          >密码<input
            v-model="password"
            type="password"
            autocomplete="current-password"
            required
            maxlength="128"
        /></label>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <button class="primary" :disabled="busy">
          {{ busy && !preparing ? '正在登录…' : '登录'
          }}<span aria-hidden="true">↗</span>
        </button>
        <div class="demo-login">
          <h3>体验武大案例</h3>
          <p>
            打开本浏览器专属的完整推演。分析员可再跑一场，复核员可回放并下载报告。
          </p>
          <div class="actions">
            <button
              type="button"
              :disabled="busy"
              @click="enterDemo('analyst')"
            >
              {{ preparing === 'analyst' ? '正在载入…' : '以分析员体验' }}
            </button>
            <button
              type="button"
              :disabled="busy"
              @click="enterDemo('reviewer')"
            >
              {{ preparing === 'reviewer' ? '正在载入…' : '以复核员体验' }}
            </button>
          </div>
        </div>
      </form>
    </section>
  </main>
</template>
