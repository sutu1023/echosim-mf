<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, messageOf, type Project } from './api'

interface DocumentInfo {
  id: string
  filename: string
  page_count: number
  byte_count: number
  sha256: string
}
interface SourcePage {
  document_id: string
  filename: string
  page: number
  page_count: number
  text: string
}
export interface EvidenceHit {
  id: string
  document_id: string
  filename: string
  page: number
  text: string
}

const props = defineProps<{ project: Project }>()
const base = '/projects/' + props.project.id
const documents = ref<DocumentInfo[]>([])
const selected = ref('')
const pageNumber = ref(1)
const source = ref<SourcePage | null>(null)
const query = ref('')
const hits = ref<EvidenceHit[]>([])
const searched = ref(false)
const loading = ref(false)
const submitting = ref(false)
const searching = ref(false)
const message = ref('')
const problem = ref('')
const fileInput = ref<HTMLInputElement | null>(null)
let pageRequest = 0

async function refresh() {
  loading.value = true
  try {
    documents.value = await api<DocumentInfo[]>(base + '/documents')
    if (documents.value.length && !selected.value)
      selected.value = documents.value[0].id
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    loading.value = false
  }
}

async function ingest(file?: File) {
  submitting.value = true
  problem.value = ''
  message.value = ''
  try {
    const form = new FormData()
    if (file) form.append('file', file)
    const doc = await api<DocumentInfo & { created: boolean }>(
      base + (file ? '/documents' : '/documents/case'),
      {
        method: 'POST',
        form: file ? form : undefined,
      },
    )
    selected.value = doc.id
    message.value = doc.created
      ? '材料已入库，已建立 ' + doc.page_count + ' 页的检索索引。'
      : '项目中已有同一份材料，可直接检索。'
    await refresh()
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    submitting.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}

function chooseFile() {
  const file = fileInput.value?.files?.[0]
  if (file) ingest(file)
}

async function search() {
  searching.value = true
  problem.value = ''
  try {
    hits.value = await api<EvidenceHit[]>(
      base + '/evidence/search?q=' + encodeURIComponent(query.value),
    )
    searched.value = true
  } catch (cause) {
    problem.value = messageOf(cause)
  } finally {
    searching.value = false
  }
}

async function openPage(id: string, page: number) {
  const current = ++pageRequest
  problem.value = ''
  selected.value = id
  pageNumber.value = page
  try {
    const result = await api<SourcePage>(
      base + '/documents/' + id + '/pages/' + page,
    )
    if (pageRequest === current) source.value = result
  } catch (cause) {
    if (pageRequest === current) {
      source.value = null
      problem.value = messageOf(cause)
    }
  }
}

function changeDocument() {
  source.value = null
  pageNumber.value = 1
  pageRequest++
}
onMounted(refresh)
</script>

<template>
  <section class="panel evidence-panel">
    <div class="panel-title">
      <h2>项目材料</h2>
      <span class="count">{{ documents.length }}</span>
    </div>
    <p class="panel-note">
      上传背景 PDF 或载入内置案例，保留每个片段的来源页码。
    </p>
    <div v-if="project.role === 'analyst'" class="actions">
      <button class="primary" :disabled="submitting" @click="ingest()">
        {{ submitting ? '正在解析…' : '载入武大案例' }}
      </button>
      <button :disabled="submitting" @click="fileInput?.click()">
        上传 PDF
      </button>
      <input
        ref="fileInput"
        class="visually-hidden"
        type="file"
        accept="application/pdf,.pdf"
        aria-label="上传 PDF 文件"
        @change="chooseFile"
      />
    </div>
    <p v-if="message" class="notice" role="status">{{ message }}</p>
    <p v-if="problem" class="error" role="alert">{{ problem }}</p>
    <p v-if="loading" class="muted" role="status">正在读取材料…</p>
    <p v-else-if="!documents.length" class="empty">项目还没有材料。</p>
    <ul v-else class="document-list">
      <li v-for="doc in documents" :key="doc.id">
        <div>
          <strong>{{ doc.filename }}</strong
          ><small
            >{{ doc.page_count }} 页 ·
            {{ (doc.byte_count / 1048576).toFixed(2) }} MiB</small
          >
        </div>
        <button @click="openPage(doc.id, 1)">阅读原文</button>
      </li>
    </ul>
    <h3>检索材料</h3>
    <form class="search-line" @submit.prevent="search">
      <input
        v-model.trim="query"
        aria-label="中文检索问题"
        required
        maxlength="300"
        placeholder="校方作出处分的时间线"
      />
      <button :disabled="searching">
        {{ searching ? '正在检索…' : '检索' }}
      </button>
    </form>
    <p v-if="searched && !hits.length" class="empty" role="status">
      未找到相应依据。
    </p>
    <ol v-if="hits.length" class="hit-list">
      <li v-for="hit in hits" :key="hit.id">
        <button @click="openPage(hit.document_id, hit.page)">
          第 {{ hit.page }} 页 · {{ hit.filename }}
        </button>
        <p>{{ hit.text.slice(0, 170) }}</p>
      </li>
    </ol>
    <section v-if="documents.length" class="reader">
      <h3>来源阅读器</h3>
      <form
        class="reader-controls"
        @submit.prevent="openPage(selected, pageNumber)"
      >
        <label
          >材料<select v-model="selected" @change="changeDocument">
            <option v-for="doc in documents" :value="doc.id" :key="doc.id">
              {{ doc.filename }}
            </option>
          </select></label
        >
        <label
          >物理页码<input
            v-model.number="pageNumber"
            type="number"
            min="1"
            :max="documents.find((d) => d.id === selected)?.page_count"
            required
        /></label>
        <button>打开原文</button>
      </form>
      <article v-if="source" class="source-text">
        <header>
          <strong
            >第 {{ source.page }} 页 / 共 {{ source.page_count }} 页</strong
          >
          <a
            :href="
              '/api/v1' +
              base +
              '/documents/' +
              source.document_id +
              '/pdf#page=' +
              source.page
            "
            target="_blank"
            rel="noopener"
            >查看 PDF ↗</a
          >
        </header>
        <p>{{ source.text || '本页没有可提取文字。' }}</p>
      </article>
    </section>
  </section>
</template>
