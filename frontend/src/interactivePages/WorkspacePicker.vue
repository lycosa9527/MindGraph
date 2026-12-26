<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'

import {
  Check,
  Download,
  FileUp,
  FolderOpen,
  GitFork,
  LoaderCircle,
  Puzzle,
  Search,
  Store,
  Trash2,
  X,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

import { type PageSource, pageSource } from './deck'
import { type ImportedSkill, importPresentationSkill } from './skillImport'
import {
  type SkillSummary,
  isCatalogIdentity,
  readSkill,
  skillApi,
  useSkillBrowser,
} from './useSkillBrowser'
import type { InstalledSkill, Selection } from './workspaceState'

type Tab = 'installed' | 'market' | 'diagrams'
interface CatalogEntry {
  slug: string
  name: string
  publisher: string
  namespace?: string
  description: string
  version: string
}

const props = defineProps<{ initial: Tab; selection: Selection }>()
const emit = defineEmits<{
  close: []
  select: [item: InstalledSkill]
  diagram: [source: PageSource]
}>()
const { t } = useLanguage()
const dialog = ref<HTMLDialogElement>()
const file = ref<HTMLInputElement>()
const folder = ref<HTMLInputElement>()
const tab = ref<Tab>(props.initial)
const { installed, hasMore, loadPage, reset, existing, findInstallation, forget } =
  useSkillBrowser()
const results = shallowRef<CatalogEntry[]>([])
const diagrams = shallowRef<{ id: string; title: string }[]>([])
const query = ref('')
const busy = ref(false)
const loading = ref(false)
const error = ref('')
const searched = ref(false)
let controller: AbortController | undefined
let debounce: ReturnType<typeof setTimeout> | undefined
const selected = (id: string) => props.selection.skills.some((item) => item.id === id)
const matches = (text: string) => text.toLowerCase().includes(query.value.trim().toLowerCase())
const saved = computed(() => diagrams.value.filter((item) => matches(item.title)))

function cancel() {
  clearTimeout(debounce)
  debounce = undefined
  controller?.abort()
  controller = undefined
  loading.value = false
  busy.value = false
}

function close() {
  cancel()
  emit('close')
}

async function run(
  action: (signal: AbortSignal) => Promise<void>,
  key = 'canvas.web.loadFailed',
  listing = false
) {
  if (busy.value) return
  cancel()
  controller = new AbortController()
  const { signal } = controller
  error.value = ''
  loading.value = listing
  busy.value = !listing
  try {
    await action(signal)
  } catch {
    if (!signal.aborted) error.value = t(key)
  } finally {
    if (!signal.aborted) {
      controller = undefined
      busy.value = false
      loading.value = false
    }
  }
}

function loadMore() {
  void run((signal) => loadPage(signal, query.value.trim()), 'canvas.web.loadFailed', true)
}

function refresh(delayed = false) {
  cancel()
  reset()
  error.value = ''
  if (delayed) {
    loading.value = true
    debounce = setTimeout(loadMore, 250)
  } else loadMore()
}

watch(
  query,
  (term, previous) => {
    if (term.trim() === previous.trim()) return
    if (tab.value === 'installed') refresh(true)
    if (tab.value === 'market') {
      if (loading.value) cancel()
      error.value = ''
      if (!term.trim()) browseMarket()
      else {
        results.value = []
        searched.value = false
      }
    }
  },
  { flush: 'sync' }
)

onMounted(() => {
  dialog.value?.showModal()
  if (tab.value === 'installed') return refresh()
  if (tab.value === 'market') return browseMarket()
  void run(async (signal) => {
    const { useSavedDiagramsStore } = await import('@/stores/savedDiagrams')
    signal.throwIfAborted()
    const store = useSavedDiagramsStore()
    if (!(await store.fetchDiagrams(1, 50, { force: true }))) throw new Error('diagrams')
    if (!signal.aborted) diagrams.value = store.diagrams
  })
})

onBeforeUnmount(() => {
  cancel()
  dialog.value?.close()
})

function loadDiagram(id: string) {
  void run(async (signal) => {
    const { useSavedDiagramsStore } = await import('@/stores/savedDiagrams')
    signal.throwIfAborted()
    const result = await useSavedDiagramsStore().getDiagram(id, { force: true })
    signal.throwIfAborted()
    if (!result.ok) throw new Error('diagram')
    const { asDiagramSession, createDiagramSession } = await import('@/stores/diagram')
    signal.throwIfAborted()
    const session = asDiagramSession(
      createDiagramSession({ mode: 'readonly', vueFlowId: `teaching-${id}` })
    )
    try {
      const { title, diagram_type: type, spec } = result.diagram
      const diagramType = (type === 'mind_map' ? 'mindmap' : type) as NonNullable<
        typeof session.type
      >
      const snapshot = JSON.parse(JSON.stringify(spec))
      delete snapshot.llm_results
      if (
        !session.loadFromSpec(snapshot, diagramType, { emitLoaded: false }) ||
        !session.data?.nodes.length
      ) {
        throw new Error('diagram')
      }
      const source = pageSource(
        title,
        diagramType,
        session.getSpecForSave() ?? snapshot,
        session.data.nodes,
        session.data.connections ?? [],
        (key, params) => (params ? t(key, params) : t(key))
      )
      emit('diagram', source)
    } finally {
      session.dispose()
    }
  })
}

function switchTab(next: Tab) {
  cancel()
  tab.value = next
  const hadQuery = !!query.value.trim()
  query.value = ''
  results.value = []
  searched.value = false
  error.value = ''
  if (next === 'installed') refresh()
  if (next === 'market' && !hadQuery) browseMarket()
}

async function readCatalog(signal: AbortSignal, path: string) {
  const response = await skillApi(signal, path)
  const { items }: { items: CatalogEntry[] } = await response.json()
  signal.throwIfAborted()
  if (
    !Array.isArray(items) ||
    !items.every(
      (item) =>
        isCatalogIdentity(item) &&
        typeof item.name === 'string' &&
        (item.namespace === undefined || item.namespace === item.publisher)
    )
  ) {
    throw new Error('catalog')
  }
  return items
}

function browseMarket() {
  void run(
    async (signal) => {
      results.value = []
      searched.value = false
      results.value = await readCatalog(signal, 'catalog')
    },
    'canvas.web.marketError',
    true
  )
}

function search() {
  if (busy.value) return
  if (tab.value === 'installed') return refresh()
  const term = query.value.trim()
  if (tab.value !== 'market') return
  if (!term) return browseMarket()
  void run(
    async (signal) => {
      results.value = []
      results.value = await readCatalog(signal, `catalog?q=${encodeURIComponent(term)}`)
      searched.value = true
    },
    'canvas.web.marketError',
    true
  )
}

function canSelect(id: string) {
  if (!selected(id) && props.selection.skills.length >= 3) {
    error.value = t('canvas.web.limit')
    return false
  }
  return true
}

function choose(id: string) {
  if (!canSelect(id)) return
  void run(async (signal) => {
    const row = await readSkill(signal, id)
    if (!signal.aborted) emit('select', row)
  })
}

async function install(signal: AbortSignal, skill: ImportedSkill, entry?: CatalogEntry) {
  const catalog = entry && { slug: entry.slug, publisher: entry.publisher, version: entry.version }
  const item: InstalledSkill = {
    id: crypto.randomUUID(),
    name: skill.name,
    skill: { ...skill, catalog },
  }
  await skillApi(signal, `skills/${item.id}`, {
    method: 'PUT',
    body: JSON.stringify({ name: item.name, skill: item.skill }),
  })
  signal.throwIfAborted()
  switchTab('installed')
  if (canSelect(item.id)) emit('select', item)
}

function upload(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  if (!files.length) return
  void run(async (signal) => {
    let skill: ImportedSkill
    try {
      skill = await importPresentationSkill(files, signal)
    } catch {
      if (!signal.aborted) error.value = t('canvas.web.invalidSkill')
      return
    }
    await install(signal, skill)
  }, 'editor.saveFailed')
}

function download(entry: CatalogEntry) {
  void run(async (signal) => {
    const row = await findInstallation(signal, entry)
    signal.throwIfAborted()
    if (row) {
      if (!canSelect(row.id)) return
      const item = selected(row.id) ? null : await readSkill(signal, row.id)
      signal.throwIfAborted()
      switchTab('installed')
      if (item) emit('select', item)
      return
    }
    const params = new URLSearchParams({ version: entry.version })
    if (entry.namespace) params.set('namespace', entry.namespace)
    const response = await skillApi(
      signal,
      `catalog/${encodeURIComponent(entry.slug)}/download?${params}`
    )
    const archive = new Uint8Array(await response.arrayBuffer())
    await install(signal, await importPresentationSkill(archive, signal), entry)
  }, 'canvas.web.marketError')
}

function remove(item: SkillSummary) {
  if (!window.confirm(t('canvas.web.removeSkill', { name: item.name }))) return
  void run(async (signal) => {
    const row = selected(item.id) ? await readSkill(signal, item.id) : null
    await skillApi(signal, `skills/${encodeURIComponent(item.id)}`, { method: 'DELETE' })
    signal.throwIfAborted()
    forget(item.id)
    if (row) emit('select', row)
  })
}
</script>

<template>
  <dialog
    ref="dialog"
    class="picker"
    :aria-label="t(tab === 'diagrams' ? 'canvas.web.addDiagram' : 'canvas.web.skill')"
    @cancel.prevent="close"
    @keydown.stop
  >
    <header>
      <strong v-if="tab === 'diagrams'"><I18nText k="canvas.web.addDiagram" /></strong>
      <template v-else>
        <button
          v-for="section in ['installed', 'market'] as const"
          :key="section"
          :aria-pressed="tab === section"
          @click="switchTab(section)"
        >
          <component
            :is="section === 'installed' ? Puzzle : Store"
            :size="16"
          />
          <I18nText :k="`canvas.web.${section}`" />
        </button>
      </template>
      <button
        class="close"
        :aria-label="t('common.close')"
        @click="close"
      >
        <X :size="18" />
      </button>
    </header>
    <form @submit.prevent="search">
      <Search :size="16" />
      <input
        v-model="query"
        type="search"
        autofocus
        :disabled="busy"
        :maxlength="80"
        :placeholder="
          t(
            tab === 'diagrams'
              ? 'sidebar.demo.search'
              : tab === 'installed'
                ? 'settings.models.search'
                : 'canvas.web.marketSearch'
          )
        "
        :aria-label="t('settings.models.search')"
      />
      <button
        v-if="tab === 'market'"
        :disabled="busy || !query.trim()"
      >
        <I18nText k="settings.models.search" />
      </button>
    </form>
    <div
      v-if="tab === 'installed'"
      class="imports"
    >
      <input
        ref="file"
        type="file"
        accept=".md,.zip"
        hidden
        @change="upload"
      />
      <input
        ref="folder"
        type="file"
        webkitdirectory
        multiple
        hidden
        @change="upload"
      />
      <button
        :disabled="busy || loading"
        @click="file?.click()"
      >
        <FileUp :size="15" /><I18nText k="canvas.web.importFile" />
      </button>
      <button
        :disabled="busy || loading"
        @click="folder?.click()"
      >
        <FolderOpen :size="15" /><I18nText k="sidebar.resource.courseResourcePickFolder" />
      </button>
    </div>
    <p v-if="tab === 'market'"><I18nText k="canvas.web.marketHint" /></p>
    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p>
    <p
      v-if="busy || (loading && !installed.length)"
      role="status"
    >
      <LoaderCircle
        class="spin"
        :size="16"
      /><I18nText k="common.loading" />
    </p>
    <div
      v-if="(!busy && !loading) || (tab === 'installed' && installed.length)"
      class="results"
      :inert="busy"
      :aria-busy="busy || loading"
    >
      <template v-if="tab === 'diagrams'">
        <button
          v-for="row in saved"
          :key="row.id"
          class="row"
          @click="loadDiagram(row.id)"
        >
          <GitFork :size="17" />{{ row.title }}
        </button>
        <p v-if="!saved.length"><I18nText k="training.builder.libraryNoMatch" /></p>
      </template>
      <template v-else-if="tab === 'installed'">
        <div
          v-for="item in installed"
          :key="item.id"
          class="row"
          :class="{ selected: selected(item.id) }"
        >
          <button
            class="name"
            :aria-pressed="selected(item.id)"
            @click="choose(item.id)"
          >
            <span class="indicator"
              ><Check
                v-if="selected(item.id)"
                :size="14"
            /></span>
            <span
              >{{ item.name
              }}<small v-if="item.catalog"
                >{{ item.catalog.publisher }} · {{ item.catalog.version }}</small
              ></span
            >
          </button>
          <button
            class="delete"
            :title="t('common.delete')"
            :aria-label="`${t('common.delete')} ${item.name}`"
            @click="remove(item)"
          >
            <Trash2 :size="15" />
          </button>
        </div>
        <button
          v-if="hasMore"
          class="load-more"
          :disabled="loading"
          @click="loadMore"
        >
          <I18nText :k="loading ? 'common.loading' : 'training.loadMore'" />
        </button>
        <p v-else-if="!installed.length && !error">
          <I18nText :k="query.trim() ? 'canvas.web.noMatches' : 'canvas.web.noInstalled'" />
        </p>
      </template>
      <template v-else>
        <div
          v-for="item in results"
          :key="`${item.publisher}/${item.slug}/${item.version}`"
          class="row"
        >
          <div class="name">
            <strong>{{ item.name }}</strong>
            <small>{{ item.publisher }} / {{ item.slug }} · {{ item.version }}</small>
            <p>{{ item.description }}</p>
          </div>
          <button
            class="install"
            @click="download(item)"
          >
            <component
              :is="existing(item) ? Check : Download"
              :size="15"
            /><I18nText :k="existing(item) ? 'canvas.web.use' : 'canvas.web.install'" />
          </button>
        </div>
        <p v-if="searched && !results.length && !error"><I18nText k="canvas.web.marketEmpty" /></p>
      </template>
    </div>
  </dialog>
</template>

<style scoped>
.picker {
  position: fixed;
  inset: 0;
  margin: auto;
  width: min(620px, 94vw);
  max-height: 84dvh;
  min-height: min(420px, 75dvh);
  padding: 20px;
  border: 0;
  border-radius: 16px;
  color: #202838;
  box-shadow: 0 24px 72px #101f4333;
  background: white;
  font: 14px/1.5 system-ui;
}
.picker[open] {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.picker::backdrop {
  background: #14203b50;
  backdrop-filter: blur(3px);
}
header,
form,
.imports,
.row,
button,
[role='status'] {
  display: flex;
  align-items: center;
  gap: 8px;
}
.imports {
  flex-wrap: wrap;
}
.imports button {
  border: 1px solid #dde4ef;
  padding-inline: 12px;
  font-size: 13px;
}
header button {
  font-weight: 600;
  color: #57657b;
}
form {
  border: 1px solid #d6dcea;
  border-radius: 10px;
  padding: 5px 10px;
}
form:focus-within {
  border-color: #92afe8;
  box-shadow: 0 0 0 3px #edf3ff;
}
input[type='search'] {
  flex: 1;
  min-width: 0;
  background: white;
  border: 0;
  outline: 0;
  padding: 6px 0;
}
button {
  color: inherit;
  background: transparent;
  font: inherit;
  border: 0;
  border-radius: 9px;
  min-height: 36px;
  padding: 8px;
  text-align: start;
  cursor: pointer;
  flex-shrink: 0;
  transition:
    background 140ms,
    color 140ms;
}
button:focus-visible {
  outline: 2px solid #2855be;
  outline-offset: -2px;
}
svg {
  flex: none;
}
button:disabled {
  opacity: 0.5;
  cursor: default;
}
button:hover:not(:disabled),
header button[aria-pressed='true'] {
  background: #edf3ff;
  color: #2455b8;
}
.install,
form button {
  background: #2855be;
  color: white;
  font-size: 13px;
  font-weight: 550;
  padding: 7px 12px;
}
.install:hover:not(:disabled),
form button:hover:not(:disabled) {
  background: #2046a0;
  color: white;
}
.delete {
  color: #6a778b;
}
.delete:hover:not(:disabled) {
  background: #fff0ef;
  color: #b93232;
}
.close {
  margin-inline-start: auto;
}
.load-more {
  margin-inline: auto;
  color: #2455b8;
}
p,
small {
  color: #5f6d80;
  font-size: 13px;
}
[role='alert'] {
  color: #ad3425;
}
.results {
  min-height: 72px;
  overflow: auto;
  overscroll-behavior: contain;
}
.results > p,
[role='status'] {
  text-align: center;
  justify-content: center;
  padding: 32px 12px;
}
.row {
  width: 100%;
  border: 1px solid #e4e9f1;
  border-radius: 12px;
  margin-bottom: 8px;
  padding: 6px 10px;
  overflow-wrap: anywhere;
}
button.row {
  padding: 12px 14px;
  gap: 12px;
}
.row:has(.install) {
  padding: 14px;
}
.row:not(.selected):hover {
  border-color: #cbdaee;
}
.row.selected {
  border-color: #b4cbf6;
  background: #f3f7ff;
  color: #244fa9;
}
.indicator {
  display: grid;
  place-items: center;
  width: 18px;
  height: 18px;
  flex: none;
  border: 1px solid #b5c1d5;
  border-radius: 5px;
}
.selected .indicator {
  background: #2855be;
  border-color: #2855be;
  color: white;
}
.name {
  flex: 1;
  min-width: 0;
  gap: 12px;
}
.name p {
  margin-top: 7px;
  line-height: 1.6;
}
small {
  display: block;
  margin-top: 2px;
  font-size: 12px;
}
@media (max-width: 480px) {
  .picker {
    padding: 14px;
  }
  .row:has(.install) {
    flex-direction: column;
    align-items: stretch;
  }
  .install {
    justify-content: center;
  }
}
.spin {
  animation: spin 1s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
