<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref } from 'vue'

import { Trash2, X } from '@lucide/vue'

import {
  type Collection,
  type Memory,
  type Source,
  type Thread,
  addContext,
  errorText,
  limits,
  list,
  remove,
} from './chatApi'
import { useChatLabels } from './chatLabels'

type Entry = Memory | Source | Thread
const props = defineProps<{ collection: Collection; subject: string; activeId?: string }>()
const emit = defineEmits<{ select: [thread: Thread]; deleted: []; close: [] }>()
const labels = useChatLabels()
const recall = defineModel<boolean>('recall', { required: true })
const dialog = ref<HTMLDialogElement>()
const entries = ref<Entry[]>([])
const busy = ref(false)
const failure = ref('')
const confirming = ref<string>()
const title = ref('')
const subject = ref(props.subject)
const content = ref('')
const shared = ref(false)
const sources = computed(() => props.collection === 'sources')
const maxLength = computed(() => (sources.value ? limits.sources : limits.memories))
const valid = computed(() => content.value.trim() && (!sources.value || title.value.trim()))
const controller = new AbortController()
const { signal } = controller

async function run(action: () => Promise<void>) {
  if (busy.value) return
  failure.value = ''
  busy.value = true
  confirming.value = undefined
  try {
    await action()
  } catch (error) {
    if (!signal.aborted) failure.value = errorText(error, labels.value.failed)
  } finally {
    busy.value = false
  }
}

async function refresh() {
  entries.value = await list<Entry>(props.collection, signal)
}

function save() {
  const path = props.collection
  if (path === 'threads' || !valid.value) return
  void run(async () => {
    await addContext(
      path,
      {
        subject: subject.value.trim(),
        content: content.value.trim(),
        ...(sources.value && { title: title.value.trim(), shared: shared.value }),
      },
      signal
    )
    title.value = ''
    content.value = ''
    shared.value = false
    await refresh()
  })
}

function erase(item: Entry) {
  if ('owned' in item && !item.owned) return
  void run(async () => {
    await remove(props.collection, item.id, signal)
    if (signal.aborted) return
    entries.value = entries.value.filter((entry) => entry.id !== item.id)
    if (props.collection === 'threads' && item.id === props.activeId) emit('deleted')
  })
}

onMounted(() => {
  dialog.value?.showModal()
  void run(refresh)
})
onScopeDispose(() => controller.abort())
</script>

<template>
  <dialog
    ref="dialog"
    :aria-label="labels[collection]"
    @close="emit('close')"
    @click.self="dialog?.close()"
  >
    <div class="sheet">
      <header>
        <h2>{{ labels[collection] }}</h2>
        <button
          class="ma-button ma-icon ma-quiet"
          type="button"
          :aria-label="labels.close"
          @click="dialog?.close()"
        >
          <X :size="18" />
        </button>
      </header>
      <form
        v-if="collection !== 'threads'"
        @submit.prevent="save"
      >
        <label v-if="collection === 'memories'">
          <input
            v-model="recall"
            type="checkbox"
          />
          {{ labels.recall }}
        </label>
        <input
          v-if="sources"
          v-model="title"
          required
          :maxlength="limits.title"
          :disabled="busy"
          :placeholder="labels.title"
          :aria-label="labels.title"
        />
        <input
          v-model="subject"
          :maxlength="limits.subject"
          :disabled="busy"
          :placeholder="labels.subject"
          :aria-label="labels.subject"
        />
        <textarea
          v-model="content"
          required
          :maxlength="maxLength"
          rows="4"
          :disabled="busy"
          :placeholder="sources ? labels.content : labels.memory"
          :aria-label="sources ? labels.content : labels.memory"
        />
        <div class="actions">
          <label v-if="sources"
            ><input
              v-model="shared"
              type="checkbox"
              :disabled="busy"
            />{{ labels.share }}</label
          >
          <small>{{ content.length }}/{{ maxLength }}</small>
          <button
            class="ma-button ma-primary"
            type="submit"
            :disabled="busy || !valid"
          >
            {{ labels.save }}
          </button>
        </div>
      </form>
      <div
        v-if="failure"
        class="error"
        role="alert"
      >
        {{ failure }}
        <button
          class="ma-button"
          type="button"
          @click="run(refresh)"
        >
          {{ labels.retry }}
        </button>
      </div>
      <p
        v-else-if="busy"
        role="status"
      >
        {{ labels.loading }}
      </p>
      <p v-else-if="!entries.length">{{ labels.empty }}</p>
      <ul>
        <li
          v-for="entry in entries"
          :key="entry.id"
        >
          <button
            v-if="'updated_at' in entry"
            type="button"
            class="ma-button ma-row ma-quiet thread"
            :aria-current="activeId === entry.id"
            :disabled="busy"
            @click="emit('select', entry)"
          >
            {{ entry.title }}
            <small
              >{{ entry.subject ? `${entry.subject} · ` : ''
              }}{{ new Date(entry.updated_at).toLocaleString() }}</small
            >
          </button>
          <div
            v-else
            class="record"
          >
            <template v-if="'content' in entry">{{ entry.content }}</template>
            <template v-else>{{ entry.title }}</template>
            <small
              >{{ entry.subject || labels.global }}
              <template v-if="'shared' in entry">
                · {{ entry.shared ? labels.shared : labels.private }}</template
              >
            </small>
          </div>
          <button
            v-if="!('owned' in entry) || entry.owned"
            class="ma-button ma-icon ma-quiet ma-remove"
            type="button"
            :title="labels.remove"
            :aria-label="labels.remove"
            :disabled="busy"
            @click="confirming = entry.id"
          >
            <Trash2 :size="16" />
          </button>
          <div
            v-if="confirming === entry.id"
            class="confirm"
          >
            {{ labels.confirm }}
            <button
              class="ma-button ma-quiet"
              type="button"
              @click="confirming = undefined"
            >
              {{ labels.cancel }}
            </button>
            <button
              type="button"
              class="ma-button ma-danger"
              @click="erase(entry)"
            >
              {{ labels.remove }}
            </button>
          </div>
        </li>
      </ul>
    </div>
  </dialog>
</template>

<style scoped>
dialog {
  margin: auto 0 auto auto;
  width: min(390px, 100vw);
  max-width: 100%;
  height: 100dvh;
  max-height: 100%;
  background: var(--panel);
  color: var(--ink);
  padding: 0;
  border: none;
  box-shadow: -8px 0 38px #21165714;
  overflow-wrap: anywhere;
  font-size: 14px;
}
dialog::backdrop {
  background: #1e1b3938;
}
.sheet {
  padding: 0 18px 20px;
  min-height: 100%;
}
header,
li,
.actions,
label,
.confirm {
  display: flex;
  align-items: center;
  gap: 8px;
}
header {
  position: sticky;
  top: 0;
  justify-content: space-between;
  background: var(--panel);
  padding: 14px 0;
}
h2 {
  font-weight: 600;
  font-size: 16px;
}
form {
  display: grid;
  gap: 10px;
  margin-bottom: 16px;
}
input:not([type='checkbox']),
textarea {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 9px 12px;
  resize: vertical;
}
input[type='checkbox'] {
  accent-color: var(--ma-ring);
}
.actions,
.confirm {
  justify-content: flex-end;
  flex-wrap: wrap;
}
label {
  margin-inline-end: auto;
  font-size: 13px;
}
small {
  display: block;
  color: var(--muted);
  font-size: 12px;
}
p {
  padding: 12px 0;
  text-align: center;
  color: var(--muted);
}
li {
  flex-wrap: wrap;
  padding-block: 8px;
  border-top: 1px solid var(--line);
}
.thread,
.record {
  flex: 1;
  min-width: 0;
  text-align: start;
  color: inherit;
}
.record {
  padding-inline: 8px;
  white-space: pre-wrap;
}
.record small {
  margin-top: 5px;
}
.confirm {
  width: 100%;
}
.error {
  color: var(--ma-danger);
}
</style>
