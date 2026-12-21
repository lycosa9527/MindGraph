<script setup lang="ts">
import { nextTick, onBeforeUnmount, reactive, ref } from 'vue'

import { ArrowUp, Sparkles, Square } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { videoTime } from '@/utils/trainingCenterProgress'
import { askLesson } from '@/utils/trainingCenterStudy'

import CourseCompanionAnswer from './CourseCompanionAnswer.vue'

const props = defineProps<{ lessonId: string; currentMs: number }>()
const { t, promptLanguage } = useLanguage()
const input = ref<HTMLTextAreaElement>()
const log = ref<HTMLElement>()
const draft = ref('')
const turns = ref<{ question: string; answer: string; position: number }[]>([])
const busy = ref(false)
const failed = ref(false)
let conversation: string | undefined
let request: AbortController | undefined

function scrollEnd() {
  void nextTick(() => {
    if (log.value) log.value.scrollTop = log.value.scrollHeight
  })
}

async function send() {
  const question = draft.value.trim()
  if (!question || busy.value) return
  const turn = reactive({ question, answer: '', position: props.currentMs })
  turns.value.push(turn)
  draft.value = ''
  busy.value = true
  failed.value = false
  scrollEnd()
  request = new AbortController()
  const { signal } = request
  try {
    conversation = await askLesson(
      props.lessonId,
      {
        question,
        language: promptLanguage.value,
        position_ms: turn.position,
        conversation_id: conversation,
      },
      signal,
      (answer) => {
        turn.answer = answer
        const el = log.value
        if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 60) scrollEnd()
      }
    )
  } catch (error) {
    if (error instanceof Error && error.message === 'stale_conversation') conversation = undefined
    failed.value = !signal.aborted
    if (!turn.answer) {
      turns.value.pop()
      if (!draft.value) draft.value = question
    }
  } finally {
    busy.value = false
    request = undefined
  }
}

function suggest(key: string) {
  draft.value = t(`trainingCenter.study.${key}`)
  input.value?.focus()
}

function onKey(event: KeyboardEvent) {
  if (event.isComposing || event.shiftKey) return
  event.preventDefault()
  void send()
}

onBeforeUnmount(() => request?.abort())
</script>

<template>
  <div class="companion">
    <div
      v-if="!turns.length"
      class="welcome"
    >
      <div class="spark"><Sparkles :size="21" /></div>
      <div>
        <strong><I18nText k="trainingCenter.study.welcome" /></strong>
        <p><I18nText k="trainingCenter.study.context" /></p>
      </div>
    </div>
    <div
      v-if="!turns.length"
      class="suggestions"
    >
      <button
        v-for="key in ['explain', 'example', 'recap']"
        :key="key"
        type="button"
        @click="suggest(key)"
      >
        <I18nText :k="`trainingCenter.study.${key}`" />
      </button>
    </div>
    <div
      v-else
      ref="log"
      class="log"
      role="log"
      :aria-busy="busy"
    >
      <div
        v-for="(turn, i) in turns"
        :key="i"
      >
        <p class="question">
          <time>{{ videoTime(turn.position) }}</time>{{ turn.question }}
        </p>
        <CourseCompanionAnswer
          v-if="turn.answer"
          :text="turn.answer"
        />
        <p
          v-else-if="busy && i === turns.length - 1"
          role="status"
        >
          <I18nText k="trainingCenter.study.thinking" />
        </p>
      </div>
    </div>
    <p
      v-if="failed"
      class="error"
      role="alert"
    >
      <I18nText k="trainingCenter.study.chatError" />
    </p>
    <form @submit.prevent="send">
      <textarea
        ref="input"
        v-model="draft"
        rows="2"
        maxlength="2000"
        :aria-label="t('trainingCenter.study.ask')"
        :placeholder="t('trainingCenter.study.ask')"
        @keydown.enter="onKey"
      />
      <button
        v-if="busy"
        type="button"
        :aria-label="t('trainingCenter.study.stop')"
        @click="request?.abort()"
      >
        <Square
          :size="14"
          fill="currentColor"
        />
      </button>
      <button
        v-else
        type="submit"
        :disabled="!draft.trim()"
        :aria-label="t('trainingCenter.study.send')"
      >
        <ArrowUp :size="19" />
      </button>
    </form>
  </div>
</template>

<style scoped>
.companion {
  padding: clamp(14px, 3cqi, 24px);
}
.welcome,
.suggestions,
form {
  display: flex;
  align-items: center;
  gap: 12px;
}
.spark,
form button {
  display: grid;
  place-items: center;
  flex: 0 0 38px;
  height: 38px;
  border-radius: 12px;
  background: #e9efff;
  color: var(--accent);
}
strong {
  font-size: 16px;
}
p {
  margin: 0;
}
.welcome p,
[role='status'] {
  color: var(--muted);
}
.suggestions {
  flex-wrap: wrap;
  gap: 8px;
  margin: 18px 0;
}
.suggestions button {
  text-align: start;
  border-radius: 20px;
  border: 1px solid var(--line);
  background: white;
  padding: 7px 12px;
  font: inherit;
  font-size: 13px;
  color: var(--accent);
}
.suggestions button:hover {
  background: #f0f5ff;
}
.log {
  max-height: 340px;
  overflow: auto;
  padding-inline-end: 6px;
  line-height: 1.75;
  margin-bottom: 16px;
}
.question {
  width: fit-content;
  max-width: 90%;
  margin-inline-start: auto;
  padding: 9px 14px;
  background: #eff4ff;
  border-radius: 14px 14px 3px 14px;
  margin-bottom: 12px;
  white-space: pre-wrap;
}
time {
  color: var(--accent);
  font-size: 12px;
  margin-inline-end: 8px;
}
.error {
  color: #ab401b;
  margin-bottom: 8px;
}
form {
  border: 1px solid #cdd9eb;
  padding: 10px 12px;
  border-radius: 14px;
  align-items: flex-end;
}
form:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px #2055cf13;
}
textarea {
  flex: 1;
  min-width: 0;
  resize: vertical;
  border: 0;
  outline: none;
  font: inherit;
  color: inherit;
}
form button {
  border: 0;
  background: var(--accent);
  color: white;
  border-radius: 50%;
}
form button:disabled {
  opacity: 0.5;
}
</style>
