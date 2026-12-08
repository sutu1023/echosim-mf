<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, messageOf, type Role, type User } from './api'
import LoginLayout from './LoginLayout.vue'
import { bindVisitor, signIntoDemo } from './firstPartySession'

const props = defineProps<{ authorization?: boolean }>()

const emit = defineEmits<{ signedIn: [user: User] }>()
const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)
const preparing = ref<Role | null>(null)
onMounted(() => { bindVisitor().catch(() => {}) })
async function enterDemo(role: Role) {
  if (busy.value) return
  busy.value = true
  preparing.value = role
  error.value = ''
  try {
    const result = await signIntoDemo(role)
    if (!props.authorization) location.hash = '/projects/' + result.project_id + '/runs/' + result.run_id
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
  <LoginLayout>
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
  </LoginLayout>
</template>
