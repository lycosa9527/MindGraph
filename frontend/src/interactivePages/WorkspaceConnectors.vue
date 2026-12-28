<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref } from 'vue'

import { Cable, FileUp, Search, Store, Trash2, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { authFetch } from '@/utils/api'

interface ConnectorRow {
  id: string
  name: string
  url: string
  has_token: boolean
}

interface CatalogRow {
  name: string
  description: string
  publisher: string
  url: string
  version: string
}

const props = defineProps<{ initial: 'installed' | 'market' }>()
const emit = defineEmits<{ close: [] }>()
const { t } = useLanguage()
const dialog = ref<HTMLDialogElement>()
const file = ref<HTMLInputElement>()
const tab = ref<'installed' | 'market'>(props.initial)
const items = ref<ConnectorRow[]>([])
const results = ref<CatalogRow[]>([])
const query = ref('')
const name = ref('')
const url = ref('')
const token = ref('')
const busy = ref(false)
const loading = ref(false)
const error = ref('')
const searched = ref(false)
const more = ref(false)
const page = ref(1)
const activeQuery = ref('')
const installedUrls = computed(() => new Set(items.value.map((item) => item.url)))
let catalog: AbortController | undefined
onScopeDispose(() => catalog?.abort())

async function load() {
  const response = await authFetch('/api/teaching-workspace/connectors')
  if (!response.ok) throw new Error('load')
  const body = await response.json()
  items.value = Array.isArray(body?.items) ? body.items : []
}

async function browse(term: string, nextPage = 1) {
  catalog?.abort()
  const request = new AbortController()
  catalog = request
  loading.value = true
  error.value = ''
  if (nextPage === 1) {
    results.value = []
    searched.value = more.value = false
  }
  try {
    const seen = new Set(results.value.map((item) => item.url))
    for (let index = nextPage; index <= 6; index++) {
      const params = new URLSearchParams({ page: String(index) })
      if (term) params.set('q', term)
      const response = await authFetch(`/api/teaching-workspace/connectors/catalog?${params}`, {
        signal: request.signal,
      })
      if (!response.ok) throw new Error('catalog')
      const body = await response.json()
      if (request.signal.aborted) return
      if (!Array.isArray(body?.items)) throw new Error('Invalid connector catalog')
      const before = results.value.length
      for (const item of body.items) {
        if (!item?.url || seen.has(item.url)) continue
        seen.add(item.url)
        results.value.push(item)
      }
      more.value = body.more === true && index < 6
      page.value = index
      activeQuery.value = term
      searched.value = true
      if (!more.value || results.value.length > before) break
    }
  } catch {
    if (!request.signal.aborted) error.value = t('canvas.web.connectorMarketError')
  } finally {
    if (catalog === request) loading.value = false
  }
}

function loadMore() {
  if (loading.value || busy.value || !more.value || tab.value !== 'market') return
  void browse(activeQuery.value, page.value + 1)
}

function onScroll(event: Event) {
  const box = event.target as HTMLElement
  if (box.scrollTop + box.clientHeight < box.scrollHeight - 48) return
  loadMore()
}

onMounted(async () => {
  dialog.value?.showModal()
  busy.value = true
  try {
    await load()
    if (tab.value === 'market' && dialog.value?.open) void browse('')
  } catch {
    error.value = t('canvas.web.loadFailed')
  } finally {
    busy.value = false
  }
})

function switchTab(next: 'installed' | 'market') {
  if (tab.value === next || busy.value) return
  catalog?.abort()
  loading.value = false
  tab.value = next
  error.value = ''
  if (next === 'market' && !searched.value) void browse(query.value.trim())
}

function search() {
  if (!busy.value) void browse(query.value.trim())
}

async function save() {
  if (busy.value || !name.value.trim() || !url.value.trim()) return
  busy.value = true
  error.value = ''
  try {
    const response = await authFetch(`/api/teaching-workspace/connectors/${crypto.randomUUID()}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name.value.trim(), url: url.value.trim(), token: token.value }),
    })
    if (!response.ok) throw new Error('save')
    name.value = ''
    url.value = ''
    token.value = ''
    await load()
  } catch {
    error.value = t('canvas.web.connectorInvalid')
  } finally {
    busy.value = false
  }
}

async function install(item: CatalogRow) {
  if (busy.value || installedUrls.value.has(item.url)) return
  busy.value = true
  error.value = ''
  try {
    const response = await authFetch(`/api/teaching-workspace/connectors/${crypto.randomUUID()}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: item.name, url: item.url, token: '' }),
    })
    if (!response.ok) throw new Error('install')
    await load()
  } catch {
    error.value = t('canvas.web.connectorInvalid')
  } finally {
    busy.value = false
  }
}

async function upload(event: Event) {
  const input = event.target as HTMLInputElement
  const chosen = input.files?.[0]
  input.value = ''
  if (!chosen || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const body = new FormData()
    body.append('upload', chosen)
    const response = await authFetch('/api/teaching-workspace/connectors/upload', {
      method: 'POST',
      body,
    })
    if (!response.ok) throw new Error('upload')
    await load()
    tab.value = 'installed'
  } catch {
    error.value = t('canvas.web.connectorUploadInvalid')
  } finally {
    busy.value = false
  }
}

async function remove(id: string) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const response = await authFetch(`/api/teaching-workspace/connectors/${id}`, {
      method: 'DELETE',
    })
    if (!response.ok) throw new Error('delete')
    await load()
  } catch {
    error.value = t('canvas.web.loadFailed')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <dialog
    ref="dialog"
    class="picker"
    :aria-label="t(tab === 'market' ? 'canvas.web.connectorMarket' : 'canvas.web.connectors')"
    @cancel.prevent="emit('close')"
    @keydown.stop
  >
    <header>
      <button
        v-for="section in ['installed', 'market'] as const"
        :key="section"
        type="button"
        :aria-pressed="tab === section"
        :disabled="busy"
        @click="switchTab(section)"
      >
        <component
          :is="section === 'installed' ? Cable : Store"
          :size="16"
        />
        <I18nText
          :k="section === 'installed' ? 'canvas.web.installed' : 'canvas.web.connectorMarket'"
        />
      </button>
      <button
        class="close"
        type="button"
        :aria-label="t('common.close')"
        @click="emit('close')"
      >
        <X :size="18" />
      </button>
    </header>
    <p>
      <I18nText
        :k="tab === 'market' ? 'canvas.web.connectorCatalogNotice' : 'canvas.web.connectorHint'"
      />
    </p>
    <form
      v-if="tab === 'market'"
      class="search"
      @submit.prevent="search"
    >
      <Search :size="16" />
      <input
        v-model="query"
        type="search"
        :placeholder="t('canvas.web.connectorMarketSearch')"
        :aria-label="t('canvas.web.connectorMarketSearch')"
        maxlength="100"
        :disabled="busy"
      />
      <button :disabled="busy">
        <I18nText k="settings.models.search" />
      </button>
    </form>
    <div class="imports">
      <input
        ref="file"
        type="file"
        accept=".json,application/json"
        hidden
        @change="upload"
      />
      <button
        type="button"
        :disabled="busy"
        @click="file?.click()"
      >
        <FileUp :size="15" /><I18nText k="canvas.web.connectorUpload" />
      </button>
    </div>
    <form
      v-if="tab === 'installed'"
      class="connection"
      @submit.prevent="save"
    >
      <input
        v-model="name"
        :placeholder="t('canvas.web.connectorName')"
        :aria-label="t('canvas.web.connectorName')"
        maxlength="80"
        :disabled="busy"
      />
      <input
        v-model="url"
        :placeholder="t('canvas.web.connectorUrl')"
        :aria-label="t('canvas.web.connectorUrl')"
        maxlength="500"
        :disabled="busy"
      />
      <input
        v-model="token"
        type="password"
        :placeholder="t('canvas.web.connectorToken')"
        :aria-label="t('canvas.web.connectorToken')"
        maxlength="4096"
        :disabled="busy"
        autocomplete="off"
      />
      <button
        class="primary"
        :disabled="busy || !name.trim() || !url.trim()"
      >
        <I18nText k="canvas.web.addConnector" />
      </button>
    </form>
    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p>
    <div
      class="results"
      @scroll="onScroll"
    >
      <template v-if="tab === 'installed'">
        <p v-if="!error && !items.length"><I18nText k="canvas.web.noConnectors" /></p>
        <div
          v-for="item in items"
          :key="item.id"
          class="row"
        >
          <Cable :size="16" />
          <div>
            <strong>{{ item.name }}</strong>
            <small>{{ item.url }}</small>
          </div>
          <button
            class="delete"
            type="button"
            :aria-label="t('canvas.web.removeConnector')"
            :disabled="busy"
            @click="remove(item.id)"
          >
            <Trash2 :size="16" />
          </button>
        </div>
      </template>
      <template v-else>
        <p v-if="!error && !loading && searched && !results.length">
          <I18nText k="canvas.web.connectorMarketEmpty" />
        </p>
        <div
          v-for="item in results"
          :key="item.url"
          class="row"
        >
          <Cable :size="16" />
          <div>
            <strong>{{ item.name }}</strong>
            <small>{{ item.publisher }}{{ item.version ? ` · ${item.version}` : '' }}</small>
            <small>{{ item.description || item.url }}</small>
          </div>
          <button
            class="primary"
            type="button"
            :disabled="busy || installedUrls.has(item.url)"
            @click="install(item)"
          >
            <I18nText
              :k="
                installedUrls.has(item.url) ? 'canvas.web.connectorInstalled' : 'canvas.web.install'
              "
            />
          </button>
        </div>
        <button
          v-if="more && !loading"
          type="button"
          :disabled="busy"
          @click="loadMore"
        >
          <I18nText k="training.loadMore" />
        </button>
        <p
          v-if="loading"
          role="status"
        >
          <I18nText k="common.loading" />
        </p>
      </template>
    </div>
  </dialog>
</template>

<style scoped src="./workspaceDialog.css"></style>

<style scoped>
.results {
  max-height: min(48dvh, 420px);
}
.connection {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr);
  gap: 10px;
  padding: 14px;
  background: var(--surface);
  border-radius: 14px;
}
.connection input[type='password'],
.connection button {
  grid-column: 1 / -1;
}
@media (max-width: 480px) {
  .connection {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
