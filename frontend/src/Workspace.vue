<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { api, ApiError, messageOf, roleName, type Project, type User } from './api'
import Brand from './Brand.vue'
import ProjectPage from './ProjectPage.vue'
import PageNav from './PageNav.vue'
import { usePagination } from './pagination'
import { currentTarget, follow, incomingShares, navigate, routeNotice, settleSharedTarget } from './navigation'
import { pagesBuild, workspaceRoot } from './pagesRuntime'
import { fromFragment, home, shareFragment, type Target } from './routeTarget'

const props = defineProps<{ user: User }>()
const emit = defineEmits<{ signedOut: [] }>()
const projects = ref<Project[]>([])
const { page, pages, visible: visibleProjects } = usePagination(projects, 10)
const menuOpen = ref(false)
const main = ref<HTMLElement | null>(null)
const selected = ref<Project | null>(null)
const name = ref('')
const creating = ref(false)
const loading = ref(true)
const busy = ref(false)
const problem = ref('')
const legacyRun = ref('')
function projectTarget(id: string): Target { return { ...home, projectId: id } }
let navigation = 0

async function load() {
  const current = ++navigation
  menuOpen.value = false
  problem.value = ''
  loading.value = true
  const route = pagesBuild ? currentTarget.value : fromFragment(location.hash)
  try {
    const id = route?.projectId
    const [items, detail] = await Promise.all([
      api<Project[]>('/projects'),
      id ? api<Project>('/projects/' + id) : Promise.resolve(null),
    ])
    if (current !== navigation) return
    projects.value = items
    legacyRun.value = route?.runId || ''
    selected.value = detail
    if (detail && !route?.runId) settleSharedTarget(detail.id, '')
    creating.value = false
  } catch (cause) {
    if (current === navigation) {
      if (route && cause instanceof ApiError && [403, 404].includes(cause.status)) {
        settleSharedTarget(route.projectId, route.runId)
      }
      selected.value = null
      problem.value = messageOf(cause)
    }
  } finally {
    if (current === navigation) {
      loading.value = false
      main.value?.scrollTo({ top: 0 })
    }
  }
}

async function create() {
  busy.value = true
  problem.value = ''
  try {
    const project = await api<Project>('/projects', {
      method: 'POST',
      body: { name: name.value },
    })
    name.value = ''
    if (pagesBuild) navigate(projectTarget(project.id))
    else location.hash = '/projects/' + project.id
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}

async function logout() {
  try {
    await api('/auth/logout', { method: 'POST' })
    emit('signedOut')
  } catch (cause) {
    problem.value = messageOf(cause)
  }
}

function renamed(project: Project) {
  selected.value = project
  projects.value = projects.value.map((item) =>
    item.id === project.id ? project : item,
  )
}

if (pagesBuild) watch([() => currentTarget.value.projectId, incomingShares], load)
onMounted(() => {
  if (!pagesBuild) window.addEventListener('hashchange', load)
  load()
})
onUnmounted(() => {
  navigation++
  window.removeEventListener('hashchange', load)
})
</script>

<template>
  <div class="work-layout">
    <aside class="sidebar" @keydown.esc="menuOpen = false">
      <a :href="pagesBuild ? workspaceRoot : '#/'" @click="follow($event, home)" class="workspace-brand" aria-label="返回项目工作区"><Brand /></a>
      <button class="mobile-menu" aria-controls="workspace-menu" :aria-expanded="menuOpen" @click="menuOpen = !menuOpen">菜单</button>
      <nav id="workspace-menu" :class="{ 'nav-open': menuOpen }" aria-label="工作区导航">
        <a :href="pagesBuild ? workspaceRoot : '#/'" class="nav-current" @click="menuOpen = false; follow($event, home)"
          ><span aria-hidden="true">▤</span> 项目工作区</a
        >
      </nav>
      <div class="identity">
        <span class="avatar">{{ user.display_name.slice(0, 1) }}</span>
        <div>
          <strong>{{ user.display_name }}</strong
          ><small>{{ roleName(props.user.role) }}</small>
        </div>
      </div>
      <button class="logout" @click="logout">退出登录</button>
    </aside>
    <main ref="main" class="work-main" @click="menuOpen = false">
      <header class="topbar">
        工作区 <span>/</span> {{ selected ? '项目详情' : '所有项目' }}
      </header>
      <div class="work-content">
        <p v-if="problem || routeNotice" class="error" role="alert">
          {{ problem || routeNotice }}
          <a :href="pagesBuild ? workspaceRoot : '#/'" @click="follow($event, home)">返回项目列表</a>
        </p>
        <p v-if="loading" class="muted" role="status">正在读取项目…</p>
        <ProjectPage
          v-else-if="selected"
          :project="selected"
          :initial-run="pagesBuild ? currentTarget.runId : legacyRun"
          @changed="renamed"
        />
        <template v-else-if="!pagesBuild || !currentTarget.projectId">
          <header class="section-heading">
            <div>
              <h1>项目工作区</h1>
              <p>创建推演项目，或继续已有的分析。</p>
            </div>
            <button
              v-if="user.role === 'analyst' && !user.demo_project_id"
              class="primary"
              @click="creating = !creating"
            >
              ＋ 新建项目
            </button>
          </header>
          <form v-if="creating" class="inline-form" @submit.prevent="create">
            <label
              >项目名称<input
                v-model.trim="name"
                required
                maxlength="80"
                placeholder="例如：武大舆情推演"
            /></label>
            <button class="primary" :disabled="busy">创建项目</button
            ><button type="button" @click="creating = false">取消</button>
          </form>
          <section class="list-section">
            <h2>
              我的项目 <span class="count">{{ projects.length }}</span>
            </h2>
            <p v-if="!projects.length" class="empty">
              {{
                user.role === 'analyst'
                  ? '暂无项目。新建项目即可保存本次分析。'
                  : '暂无获授权的项目，请联系项目分析员。'
              }}
            </p>
            <PageNav v-model="page" :pages="pages" label="项目" />
            <a
              v-for="project in visibleProjects"
              :key="project.id"
              class="project-row"
              :href="(pagesBuild ? workspaceRoot : '') + shareFragment(project.id)"
              @click="follow($event, projectTarget(project.id))"
            >
              <span class="project-symbol" aria-hidden="true">≋</span>
              <div>
                <strong>{{ project.name }}</strong
                ><small
                  >{{
                    new Date(project.created_at).toLocaleDateString('zh-CN')
                  }}
                  创建</small
                >
              </div>
              <span class="pill">{{ roleName(project.role) }}</span
              ><span class="open-arrow">↗</span>
            </a>
          </section>
        </template>
      </div>
    </main>
  </div>
</template>
