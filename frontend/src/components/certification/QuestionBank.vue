<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

import { LibraryBig, Plus, Search } from '@lucide/vue'

import QuestionEditor from '@/components/certification/QuestionEditor.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  type CertLibraryQuestion,
  addCertQuestion,
  retireCertQuestion,
} from '@/utils/certificationApi'

const props = defineProps<{ questions: CertLibraryQuestion[] }>()
const emit = defineEmits<{ busy: [value: boolean]; editing: [value: boolean]; saved: [] }>()
const { t } = useLanguage()
const adding = ref(false)
const pending = ref(false)
const errorKey = ref('')
const saved = ref(false)
const addButton = ref<HTMLButtonElement>()
const search = ref('')
const topic = ref('')
const status = ref('active')
const confirmId = ref('')

const filtered = computed(() => {
  const query = search.value.trim().toLowerCase()
  return props.questions
    .filter(
      (item) =>
        (!topic.value || topic.value === item.topic) &&
        status.value === item.status &&
        `${item.stem_zh} ${item.stem_en} ${item.family_key}`.toLowerCase().includes(query)
    )
    .reverse()
})

function resetStatus(): void {
  confirmId.value = ''
  errorKey.value = ''
  saved.value = false
}
watch([search, status, topic], resetStatus, { flush: 'sync' })

function confirmRetire(id: string): void {
  resetStatus()
  confirmId.value = id
}

function edit(open: boolean): void {
  resetStatus()
  adding.value = open
  emit('editing', open)
  if (!open) void nextTick(() => addButton.value?.focus())
}

async function change(item: Parameters<typeof addCertQuestion>[0] | string): Promise<void> {
  if (pending.value) return
  pending.value = true
  emit('busy', true)
  errorKey.value = ''
  saved.value = false
  try {
    if (typeof item === 'string') {
      await retireCertQuestion(item)
      confirmId.value = ''
    } else {
      await addCertQuestion(item)
      topic.value = ''
      search.value = ''
      status.value = 'active'
      edit(false)
    }
    saved.value = true
    emit('saved')
  } catch (error) {
    errorKey.value =
      error instanceof Error && error.message === 'bad_question'
        ? 'certification.badQuestion'
        : 'certification.actionFailed'
  } finally {
    pending.value = false
    emit('busy', false)
  }
}
</script>

<template>
  <section class="course-panel bank">
    <header>
      <h2><LibraryBig :size="20" /><I18nText k="certification.libraryTitle" /></h2>
      <button
        v-if="!adding"
        ref="addButton"
        class="course-action"
        type="button"
        @click="edit(true)"
      >
        <Plus :size="17" /><I18nText k="certification.addQuestion" />
      </button>
    </header>
    <p><I18nText k="certification.localBankNote" /></p>
    <QuestionEditor
      v-if="adding"
      :error-key="errorKey"
      @save="change"
      @cancel="edit(false)"
    />
    <template v-else>
      <div class="filters">
        <div class="search">
          <Search :size="16" />
          <input
            v-model="search"
            type="search"
            :placeholder="t('certification.search')"
            :aria-label="t('certification.search')"
          />
        </div>
        <select
          v-model="topic"
          :aria-label="t('certification.topic')"
        >
          <option
            value=""
            v-text="t('certification.allTopics')"
          />
          <option
            value="theory"
            v-text="t('certification.topicTheory')"
          />
          <option
            value="platform"
            v-text="t('certification.topicPlatform')"
          />
        </select>
      </div>
      <div class="status-row">
        <button
          v-for="state in ['active', 'retired']"
          :key="state"
          type="button"
          :aria-pressed="status === state"
          @click="status = state"
        >
          <I18nText :k="state === 'active' ? 'certification.active' : 'certification.retired'" />
        </button>
        <span role="status">{{ filtered.length }}</span>
      </div>
      <p
        v-if="saved"
        role="status"
      >
        <I18nText k="certification.saved" />
      </p>
      <p
        v-if="!filtered.length"
        class="empty"
      >
        <I18nText k="certification.noMatches" />
      </p>
      <ul v-else>
        <li
          v-for="item in filtered"
          :key="item.id"
        >
          <div>
            <div class="meta">
              <span
                ><I18nText
                  :k="
                    item.topic === 'theory'
                      ? 'certification.topicTheory'
                      : 'certification.topicPlatform'
                  "
              /></span>
              <span><I18nText k="certification.family" /> · {{ item.family_key }}</span>
            </div>
            <details>
              <summary class="stem">{{ item.stem_zh }}</summary>
              <p
                v-if="item.stem_en && item.stem_en !== item.stem_zh"
                lang="en"
              >
                {{ item.stem_en }}
              </p>
              <div
                v-for="choice in item.choices"
                :key="choice.id"
                class="option"
                :class="{ correct: choice.id === item.correct_choice_id }"
              >
                <div>
                  {{ choice.zh }}
                  <small
                    v-if="choice.en && choice.en !== choice.zh"
                    lang="en"
                    >{{ choice.en }}</small
                  >
                </div>
                <I18nText
                  v-if="choice.id === item.correct_choice_id"
                  k="certification.correct"
                />
              </div>
            </details>
          </div>
          <button
            v-if="item.status === 'active' && confirmId !== item.id"
            class="retire"
            type="button"
            @click="confirmRetire(item.id)"
          >
            <I18nText k="certification.retire" />
          </button>
          <div
            v-if="confirmId === item.id"
            class="controls"
          >
            <p><I18nText k="certification.retireConfirm" /></p>
            <p
              v-if="errorKey"
              role="alert"
            >
              <I18nText :k="errorKey" />
            </p>
            <button
              class="outline-action"
              type="button"
              @click="resetStatus"
            >
              <I18nText k="common.cancel" />
            </button>
            <button
              class="course-action confirm"
              type="button"
              @click="change(item.id)"
            >
              <I18nText k="certification.retire" />
            </button>
          </div>
        </li>
      </ul>
    </template>
  </section>
</template>

<style scoped>
header,
.status-row,
.meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
header {
  justify-content: space-between;
  margin-bottom: 20px;
}
.filters {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(110px, 30%);
  gap: 12px;
}
.search {
  position: relative;
}
.search svg {
  position: absolute;
  inset-inline-start: 12px;
  top: 13px;
  color: var(--muted);
}
.bank .search input[type='search'] {
  padding-inline-start: 36px;
}
.status-row {
  margin-top: 16px;
  border-bottom: 1px solid var(--line);
  color: var(--muted);
}
.status-row button,
.retire {
  background: none;
  color: inherit;
  border: 0;
  font: inherit;
  min-height: 44px;
  padding: 6px;
}
.status-row button[aria-pressed='true'] {
  box-shadow: inset 0 -3px var(--accent);
  color: var(--accent);
  font-weight: 600;
}
.status-row span {
  margin-inline-start: auto;
  font-variant-numeric: tabular-nums;
}
.bank > p {
  padding-top: 18px;
}
ul {
  list-style: none;
  padding: 0;
}
li {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  padding-block: 18px;
}
li + li {
  border-top: 1px solid var(--line);
}
li:last-child {
  padding-bottom: 0;
}
.meta {
  font-size: 12px;
  color: var(--muted);
}
.meta > span:first-child {
  background: #edf3ff;
  color: var(--accent);
  border-radius: 6px;
  padding: 4px 8px;
  font-weight: 600;
}
.stem {
  font-size: 15px;
  margin-top: 8px;
  white-space: pre-wrap;
  cursor: pointer;
}
.stem:hover,
details[open] .stem {
  color: var(--accent);
}
.option {
  margin-top: 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  background: #f6f8fb;
  padding: 10px 14px;
  border-radius: 8px;
}
.option small {
  display: block;
  color: var(--muted);
}
.option.correct {
  color: #08704f;
  background: #e9f8f1;
  font-weight: 600;
}
.retire {
  color: var(--muted);
}
.retire:hover {
  color: #a33713;
}
.controls {
  grid-column: 1 / -1;
  background: #fff6ec;
  border-radius: 12px;
  padding: 16px;
}
.controls p {
  flex-basis: 100%;
}
.controls .confirm {
  background: #ae3c14;
}
@container (max-width: 390px) {
  .filters {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
