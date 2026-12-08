<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import { messageOf, type User } from './api'
import { openAuthorization, type Intent } from './pagesAuthorization'
import LoginLayout from './LoginLayout.vue'
import { routeNotice } from './navigation'

const emit = defineEmits<{ signedIn: [user: User] }>()
const waiting = ref(false)
const problem = ref('')
let pending: ReturnType<typeof openAuthorization> | null = null

async function start(intent: Intent) {
  if (waiting.value) return
  problem.value = ''
  waiting.value = true
  try {
    pending = openAuthorization(intent)
    emit('signedIn', await pending.result)
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    pending = null
    waiting.value = false
  }
}
onUnmounted(() => pending?.cancel())
</script>
<template>
  <LoginLayout>
    <section class="login-form">
      <h2>登录工作区</h2>
      <p v-if="routeNotice" class="error" role="alert">{{ routeNotice }}</p>
      <p>在原站窗口确认身份后，回到此处访问项目。</p>
      <button class="primary" :disabled="waiting" @click="start('session')">登录或继续已有会话</button>
      <div class="demo-login">
        <h3>体验武大案例</h3>
        <p>打开本浏览器专属的完整推演，继续查看已有的运行与报告。</p>
        <div class="actions">
          <button :disabled="waiting" @click="start('analyst')">以分析员体验</button>
          <button :disabled="waiting" @click="start('reviewer')">以复核员体验</button>
        </div>
      </div>
      <p v-if="waiting" role="status">等待原站窗口确认授权…</p>
      <button v-if="waiting" @click="pending?.cancel()">取消授权</button>
      <p v-if="problem" class="error" role="alert">{{ problem }}</p>
    </section>
  </LoginLayout>
</template>
