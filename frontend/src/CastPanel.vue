<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, messageOf, type Project } from './api'
import type { Citation } from './workflow'
import SourceDetail from './SourceDetail.vue'

const props = defineProps<{ project: Project }>()
interface Profile {
  id: string
  category: string
  identity: string
  focus: string
  stance: string
  source: Citation
}
interface Snapshot {
  id: string
  created_at: string
  model: string
  question: string
  announcement: string
  rounds: number
  roles: Profile[]
}
const path = '/projects/' + props.project.id + '/environments'
const items = ref<Pick<Snapshot, 'id' | 'created_at' | 'rounds'>[]>([])
const current = ref<Snapshot | null>(null)
const selected = ref<Profile | null>(null)
const rounds = ref(4),
  busy = ref(false),
  problem = ref('')
let selectionRequest = 0

async function open(id: string) {
  const request = ++selectionRequest
  problem.value = ''
  try {
    const snapshot = await api<Snapshot>(path + '/' + id)
    if (request !== selectionRequest) return
    current.value = snapshot
    selected.value = null
  } catch (cause) {
    if (request === selectionRequest) problem.value = messageOf(cause)
  }
}
async function load() {
  items.value = await api(path)
  if (items.value.length) await open(items.value[0].id)
}
async function save() {
  busy.value = true
  problem.value = ''
  try {
    await api<Snapshot>(path, {
      method: 'POST',
      body: { rounds: rounds.value },
    })
    await load()
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}
onMounted(() => load().catch((cause) => (problem.value = messageOf(cause))))
</script>
<template>
  <section class="panel">
    <header class="panel-title">
      <h2>推演环境</h2>
      <span v-if="current" class="pill">环境已就绪</span>
    </header>
    <p class="panel-note">检查六类角色的材料依据，保存本次推演的初始条件。</p>
    <form
      v-if="project.role === 'analyst'"
      class="reader-controls"
      @submit.prevent="save"
    >
      <label
        >每个平台的轮数<input
          type="number"
          v-model.number="rounds"
          min="1"
          max="8"
          required
      /></label>
      <button class="primary" :disabled="busy">
        {{ busy ? '正在准备…' : '保存环境快照' }}
      </button>
    </form>
    <p v-if="problem" class="error" role="alert">{{ problem }}</p>
    <p v-if="!current" class="empty">尚无环境快照。完成图谱后可准备角色。</p>
    <template v-else>
      <label class="history-selector"
        >历史快照<select
          :value="current.id"
          @change="open(($event.target as HTMLSelectElement).value)"
        >
          <option v-for="item in items" :key="item.id" :value="item.id">
            {{ new Date(item.created_at).toLocaleString('zh-CN') }} · 各
            {{ item.rounds }} 轮 · {{ item.id.slice(0, 6) }}
          </option>
        </select></label
      >
      <div class="scenario-box">
        <span class="pill">推演原题</span>
        <h3>{{ current.question }}</h3>
        <p><strong>假设公告</strong>　{{ current.announcement }}</p>
        <small
          >短帖 / 论坛 · 各 {{ current.rounds }} 轮 · {{ current.model }}</small
        >
      </div>
      <h3>模拟角色</h3>
      <div class="cast-grid">
        <article v-for="role in current.roles" :key="role.id" class="cast-card">
          <span class="pill">{{ role.category }}</span>
          <h4>{{ role.identity }}</h4>
          <p><b>关注点</b> {{ role.focus }}</p>
          <p><b>模拟立场</b> {{ role.stance }}</p>
          <button @click="selected = role">
            查看依据 · 第 {{ role.source.page }} 页
          </button>
        </article>
      </div>
      <SourceDetail
        v-if="selected"
        :project-id="project.id"
        :source="selected.source"
        :label="selected.category + '画像依据'"
      />
    </template>
  </section>
</template>
