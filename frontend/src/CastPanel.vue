<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, messageOf, type Project } from './api'
import type { Citation } from './workflow'
import SourceDetail from './SourceDetail.vue'
import PageNav from './PageNav.vue'
import { usePagination } from './pagination'

const props = defineProps<{ project: Project }>()
interface Profile {
  id: string
  category: string
  identity: string
  focus: string
  stance: string
  source: Citation
  graph_label?: string
}
interface Snapshot {
  id: string
  created_at: string
  model: string
  question: string
  announcement: string
  rounds: number
  roles: Profile[]
  profile?: string
  total_steps?: number
}
const path = '/projects/' + props.project.id + '/environments'
const items = ref<Pick<Snapshot, 'id' | 'created_at' | 'rounds'>[]>([])
const current = ref<Snapshot | null>(null)
const selected = ref<Profile | null>(null)
const profile = ref<'full' | 'quick'>('full'),
  category = ref(''),
  busy = ref(false),
  problem = ref('')
const categories = computed(() => [
  ...new Set(current.value?.roles.map((role) => role.category)),
])
const displayed = computed(
  () =>
    current.value?.roles.filter(
      (role) => !category.value || role.category === category.value,
    ) || [],
)
const { page, pages, visible: visibleRoles } = usePagination(displayed, 6)
watch(category, () => { page.value = 1; selected.value = null })
watch(page, () => { selected.value = null })
let selectionRequest = 0

async function open(id: string) {
  const request = ++selectionRequest
  problem.value = ''
  try {
    const snapshot = await api<Snapshot>(path + '/' + id)
    if (request !== selectionRequest) return
    current.value = snapshot
    selected.value = null
    category.value = ''
    page.value = 1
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
      body: { profile: profile.value },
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
    <p class="panel-note">
      选择规模并保存初始条件，可逐个核对合成角色的材料依据。
    </p>
    <form
      v-if="project.role === 'analyst'"
      class="reader-controls"
      @submit.prevent="save"
    >
      <label
        >推演规模<select v-model="profile">
          <option value="full">
            完整 · 50 名角色 · 每平台 40 轮 · 320 个决策
          </option>
          <option value="quick">
            快速 · 6 名角色 · 每平台 2 轮 · 8 个决策
          </option>
        </select></label
      >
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
          >短帖 / 论坛 · 各 {{ current.rounds }} 轮 ·
          {{ current.total_steps || current.rounds * 4 }} 个决策 ·
          {{ current.model }}</small
        >
      </div>
      <div class="panel-title">
        <h3>模拟角色（{{ current.roles.length }}）</h3>
        <label
          >群体类别<select v-model="category">
            <option value="">全部群体</option>
            <option v-for="c in categories" :key="c">{{ c }}</option>
          </select></label
        >
      </div>
      <PageNav v-model="page" :pages="pages" label="角色" />
      <div class="cast-grid">
        <article v-for="role in visibleRoles" :key="role.id" class="cast-card">
          <span class="pill">{{ role.category }}</span>
          <h4>{{ role.identity }}</h4>
          <p><b>关注点</b> {{ role.focus }}</p>
          <p><b>模拟立场</b> {{ role.stance }}</p>
          <p v-if="role.graph_label"><b>图谱实体</b> {{ role.graph_label }}</p>
          <button @click="selected = role">
            查看依据 · 第 {{ role.source.page }} 页
          </button>
          <SourceDetail v-if="selected?.id === role.id" :project-id="project.id"
            :source="role.source" :label="role.category + '画像依据'" />
        </article>
      </div>
    </template>
  </section>
</template>
