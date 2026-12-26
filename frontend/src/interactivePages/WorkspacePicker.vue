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
import { zipSync } from 'fflate'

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

async function storePackage(signal: AbortSignal, id: string, archive?: Uint8Array) {
  const body = new FormData()
  if (archive) {
    body.append(
      'file',
      new Blob([new Uint8Array(archive)], { type: 'application/zip' }),
      'skill.zip'
    )
  }
  await skillApi(signal, `skills/${encodeURIComponent(id)}/package`, { method: 'PUT', body })
}

async function archiveOf(files: File[]) {
  if (files.length === 1 && /\.zip$/i.test(files[0].name) && !files[0].webkitRelativePath) {
    return new Uint8Array(await files[0].arrayBuffer())
  }
  if (files.length === 1 && /\.md$/i.test(files[0].name) && !files[0].webkitRelativePath) {
    return undefined
  }
  const entries: Record<string, Uint8Array> = {}
  for (const file of files) {
    entries[file.webkitRelativePath || file.name] = new Uint8Array(await file.arrayBuffer())
  }
  return zipSync(entries)
}

async function install(
  signal: AbortSignal,
  skill: ImportedSkill,
  entry?: CatalogEntry,
  archive?: Uint8Array
) {
  const catalog = entry && {
    slug: entry.slug,
    publisher: entry.publisher,
    version: entry.version,
    namespace: entry.namespace,
  }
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
  if (entry) await storePackage(signal, item.id)
  else if (archive) await storePackage(signal, item.id, archive)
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
    let archive: Uint8Array | undefined
    try {
      skill = await importPresentationSkill(files, signal)
      archive = await archiveOf(files)
    } catch {
      if (!signal.aborted) error.value = t('canvas.web.invalidSkill')
      return
    }
    await install(signal, skill, undefined, archive)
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
    <form
      class="search"
      @submit.prevent="search"
    >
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

<style scoped src="./workspaceDialog.css"></style>

<style scoped>
.picker {
  min-height: min(420px, 75dvh);
}
.load-more {
  margin-inline: auto;
  color: var(--focus);
}
button.row {
  padding: 12px 14px;
  justify-content: start;
}
.row:has(.install) {
  padding: 14px;
}
.row:not(.selected):hover {
  border-color: #cbdaee;
}
.row.selected {
  border-color: var(--focus);
  background: var(--wash);
  color: var(--focus);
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
  background: var(--focus);
  border-color: var(--focus);
  color: white;
}
.name {
  flex: 1;
  min-width: 0;
  justify-content: start;
  gap: 12px;
}
.name p {
  margin-top: 7px;
  line-height: 1.6;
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
