<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { useLanguage } from '@/composables/core/useLanguage'
import { authFetch } from '@/utils/api'
import { deliverExportFile } from '@/utils/deliverExportFile'
import { canvasExportSuggestedFilename } from '@/utils/exportSavePicker'
import { encodeMgFileContents } from '@/utils/mgInterchange'

import DiagramBranch from './DiagramBranch.vue'

type Branch = { id: string; parent: string | null; text: string }
type Change = { before: Branch | null; after: Branch | null }
type Review = {
  revision: number
  nodes: Branch[]
  pending: { id: string; nodes: Branch[]; diff: Change[] } | null
  history: { revision: number; topic: string | null; count: number }[]
}
type Operation = 'add' | 'rename' | 'move' | 'delete'

const props = defineProps<{ threadId: string; reloadKey: number }>()
const { currentLanguage } = useLanguage()
const copy = computed(() =>
  currentLanguage.value.startsWith('zh')
    ? {
        map: '私有思维导图',
        original: '查看修改前的版本',
        preview: '预览修改',
        confirm: '确认修改',
        reject: '拒绝',
        changes: '修改明细',
        undo: '撤销',
        history: '历史版本',
        empty: '空白',
        download: '导出已确认的 .mg',
        add: '添加子节点',
        rename: '重命名',
        move: '移动到',
        delete: '删除整条分支',
        select: '选择节点进行编辑',
        text: '节点文字',
        cancel: '取消',
        conflict: '导图已更新，请重新查看。',
        invalid: '无法应用此修改，请检查节点文字、层级或数量。',
        error: '导图请求失败。',
        retry: '重新加载',
      }
    : {
        map: 'Private mind map',
        original: 'Show original version',
        preview: 'Preview changes',
        confirm: 'Confirm changes',
        reject: 'Reject',
        changes: 'Changes',
        undo: 'Undo',
        history: 'History',
        empty: 'Empty',
        download: 'Export confirmed .mg',
        add: 'Add child',
        rename: 'Rename',
        move: 'Move to',
        delete: 'Delete branch',
        select: 'Select a node to edit',
        text: 'Node label',
        cancel: 'Cancel',
        conflict: 'The map changed. Review the latest version.',
        invalid: 'Check the node label, map depth or node count.',
        error: 'Mind map request failed.',
        retry: 'Reload',
      }
)
const review = ref<Review | null>(null)
const pending = computed(() => review.value?.pending)
const nodes = computed(() => pending.value?.nodes ?? review.value?.nodes ?? [])
const selected = ref<string | null>(null)
const target = computed(() => nodes.value.find((node) => node.id === selected.value))
const op = ref<Operation>('add')
const text = ref('')
const parent = ref('')
const busy = ref(false)
const error = ref('')
const viewingOriginal = ref(false)
const changed = computed(
  () => new Set(viewingOriginal.value ? [] : pending.value?.diff.map((d) => d.after?.id ?? ''))
)
const displayed = computed(() =>
  viewingOriginal.value ? (review.value?.nodes ?? []) : nodes.value
)
const parents = computed(() => {
  const excluded = new Set([selected.value])
  function excludeChildren(id: string | null) {
    for (const node of nodes.value) {
      if (node.parent === id) {
        excluded.add(node.id)
        excludeChildren(node.id)
      }
    }
  }
  if (selected.value) excludeChildren(selected.value)
  return nodes.value.filter((node) => !excluded.has(node.id) && node.id !== target.value?.parent)
})

function selectNode(id: string | null) {
  selected.value = id
  op.value = 'add'
  text.value = ''
  parent.value = ''
}

watch(op, (value) => {
  text.value = value === 'rename' ? (target.value?.text ?? '') : ''
  parent.value = parents.value[0]?.id ?? ''
})

function path(node: Branch, list: Branch[]) {
  const labels = [node.text]
  let ancestor = node.parent
  while (ancestor) {
    const item = list.find((entry) => entry.id === ancestor)
    if (!item) break
    labels.unshift(item.text)
    ancestor = item.parent
  }
  return labels.join(' › ')
}

let active: AbortController | null = null
let reloadQueued = false

async function request(suffix = '', operations?: object[]) {
  if (!props.threadId || busy.value) return
  const controller = new AbortController()
  active = controller
  const { signal } = controller
  busy.value = true
  error.value = ''
  const url = `/api/mindagent/threads/${encodeURIComponent(props.threadId)}/diagram`
  const exporting = suffix === '/export'
  const revision = review.value?.revision
  try {
    let response = await authFetch(
      exporting ? `${url}/export?revision=${revision}` : url + suffix,
      suffix && !exporting
        ? {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ revision, operations }),
            signal,
          }
        : { signal }
    )
    if (signal.aborted) return
    const conflict = response.status === 409 && !!suffix
    if (conflict) {
      response = await authFetch(url, { signal })
      if (signal.aborted) return
      error.value = copy.value.conflict
    }
    if (response.status === 422) {
      error.value = copy.value.invalid
      return
    }
    if (!response.ok) {
      if ([401, 403, 404].includes(response.status)) review.value = null
      throw new Error()
    }
    if (exporting && !conflict) {
      const bytes = await encodeMgFileContents(await response.text())
      if (signal.aborted) return
      const filename = canvasExportSuggestedFilename(review.value?.nodes[0]?.text ?? '', 'mg')
      await deliverExportFile(new Blob([new Uint8Array(bytes)]), filename)
    } else {
      const data: Review = await response.json()
      if (signal.aborted) return
      review.value = data
      selectNode(null)
      viewingOriginal.value = false
    }
  } catch {
    if (!signal.aborted) error.value = copy.value.error
  } finally {
    if (active === controller) {
      active = null
      busy.value = false
      if (reloadQueued) {
        reloadQueued = false
        void request()
      }
    }
  }
}

watch(
  () => [props.threadId, props.reloadKey] as const,
  ([id], old) => {
    if (id !== old?.[0]) {
      active?.abort()
      review.value = null
      selectNode(null)
      busy.value = false
      reloadQueued = false
      error.value = ''
    }
    if (busy.value) reloadQueued = true
    else void request()
  },
  { immediate: true, flush: 'sync' }
)
onBeforeUnmount(() => {
  reloadQueued = false
  active?.abort()
})

function preview() {
  if (!target.value || pending.value) return
  const id = target.value.id
  const operation = op.value
  const edit = {
    op: operation,
    id: operation === 'add' ? `n${crypto.getRandomValues(new Uint32Array(3)).join('-')}` : id,
    parent: operation === 'add' ? id : operation === 'move' ? parent.value : undefined,
    text: operation === 'add' || operation === 'rename' ? text.value.trim() : undefined,
  }
  void request('/proposals', [edit])
}
</script>

<template>
  <section
    v-if="nodes.length || error"
    class="diagram-review"
    :aria-busy="busy"
  >
    <div
      v-if="error"
      role="alert"
      class="row"
    >
      {{ error }}
      <button
        class="ma-button"
        type="button"
        :disabled="busy"
        @click="request()"
      >
        {{ copy.retry }}
      </button>
    </div>
    <template v-if="review && displayed[0]">
      <header class="row">
        <strong>{{ copy.map }}</strong>
        <span>v{{ review.revision }}</span>
        <button
          v-if="review.nodes.length"
          class="ma-button"
          type="button"
          :disabled="busy"
          @click="request('/export')"
        >
          {{ copy.download }}
        </button>
        <button
          v-if="!pending && review.history.length"
          class="ma-button"
          type="button"
          :disabled="busy"
          @click="request('/undo')"
        >
          {{ copy.undo }}
        </button>
      </header>
      <label
        v-if="pending && review.nodes.length"
        class="row"
      >
        <input
          v-model="viewingOriginal"
          type="checkbox"
        />
        {{ copy.original }} · v{{ review.revision }}
      </label>
      <div
        class="viewport"
        tabindex="0"
        :aria-label="copy.map"
      >
        <DiagramBranch
          :node="displayed[0]"
          :nodes="displayed"
          :changed="changed"
          :selected="selected"
          :readonly="busy || !!pending"
          @select="selectNode"
        />
      </div>
      <template v-if="pending">
        <details open>
          <summary>{{ copy.changes }} ({{ pending.diff.length }})</summary>
          <ul class="changes">
            <li
              v-for="change in pending.diff"
              :key="change.after?.id ?? change.before?.id"
            >
              <del v-if="change.before">{{ path(change.before, review.nodes) }}</del>
              <span v-if="change.before && change.after"> → </span>
              <ins v-if="change.after">{{ path(change.after, pending.nodes) }}</ins>
            </li>
          </ul>
        </details>
        <div class="row">
          <button
            type="button"
            class="ma-button ma-primary"
            :disabled="busy || viewingOriginal"
            @click="request(`/proposals/${pending.id}/confirm`)"
          >
            {{ copy.confirm }}
          </button>
          <button
            class="ma-button"
            type="button"
            :disabled="busy"
            @click="request(`/proposals/${pending.id}/reject`)"
          >
            {{ copy.reject }}
          </button>
        </div>
      </template>
      <form
        v-else-if="target"
        class="row"
        @submit.prevent="preview"
      >
        <select
          v-model="op"
          :aria-label="copy.changes"
          :disabled="busy"
        >
          <option value="add">{{ copy.add }}</option>
          <option value="rename">{{ copy.rename }}</option>
          <option
            v-if="target.parent && parents.length"
            value="move"
          >
            {{ copy.move }}
          </option>
          <option
            v-if="target.parent"
            value="delete"
          >
            {{ copy.delete }}
          </option>
        </select>
        <select
          v-if="op === 'move'"
          v-model="parent"
          :disabled="busy"
          :aria-label="copy.move"
          required
        >
          <option
            v-for="node in parents"
            :key="node.id"
            :value="node.id"
          >
            {{ path(node, nodes) }}
          </option>
        </select>
        <input
          v-else-if="op !== 'delete'"
          v-model="text"
          :disabled="busy"
          :placeholder="copy.text"
          :aria-label="copy.text"
          maxlength="160"
          required
        />
        <button
          type="submit"
          class="ma-button ma-primary"
          :disabled="busy || (op === 'rename' && text.trim() === target.text)"
        >
          {{ copy.preview }}
        </button>
        <button
          class="ma-button ma-quiet"
          type="button"
          :disabled="busy"
          @click="selectNode(null)"
        >
          {{ copy.cancel }}
        </button>
      </form>
      <span v-else>{{ copy.select }}</span>
      <details v-if="review.history.length">
        <summary>{{ copy.history }} ({{ review.history.length }})</summary>
        <div
          v-for="entry in review.history"
          :key="entry.revision"
        >
          v{{ entry.revision }} · {{ entry.topic ?? copy.empty }} ({{ entry.count }})
        </div>
      </details>
    </template>
  </section>
</template>

<style scoped>
.diagram-review {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  gap: 0.75rem;
  padding: 1rem;
  border: 1px solid var(--ma-line);
  border-radius: 0.75rem;
  font-size: 0.875rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}
.viewport,
.changes {
  padding: 0.75rem;
  overflow: auto;
  max-height: 22rem;
  background: var(--el-fill-color-lighter, #f8fafc);
  border-radius: 0.5rem;
}
.changes {
  margin-block: 0.5rem 0;
  max-height: 10rem;
  list-style: none;
}
del,
[role='alert'] {
  color: var(--el-color-danger-dark-2, #b91c1c);
}
ins {
  color: var(--el-color-success-dark-2, #166534);
}
select,
input:not([type='checkbox']) {
  max-width: 100%;
  min-width: 0;
  min-height: var(--ma-size);
  padding: 0.4rem 0.7rem;
  background: var(--ma-panel);
  border: 1px solid var(--ma-line);
  color: inherit;
  border-radius: var(--ma-radius);
  font: inherit;
}
form input {
  flex: 1 1 10rem;
}
summary,
select:enabled {
  cursor: pointer;
}
</style>
