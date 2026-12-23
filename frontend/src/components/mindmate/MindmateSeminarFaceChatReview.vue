<script setup lang="ts">
/**
 * 纪要 / 时间轴 / 逐字稿 for one saved face-to-face session.
 */
import { computed, nextTick, onBeforeUnmount, ref, toRef, watch } from 'vue'

import { Sparkles } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useFaceChatReviewDrafts } from '@/composables/mindmate/useFaceChatReviewDrafts'
import {
  downloadMindMapMg,
  faceChatDiagramFilename,
  mindMapSpecFromFaceMinutes,
} from '@/utils/seminarFaceChatMindMap'
import {
  FACE_CHAT_TEMPLATE_IDS,
  type FaceChatReviewTab,
  type FaceChatTemplateId,
  faceChatMinutes,
  faceChatTemplateLabelKey,
  faceChatTimeline,
  faceChatVerbatimLines,
} from '@/utils/seminarFaceChatReview'
import { type VoiceNotesTurn, fitVoiceNotesTextarea } from '@/utils/voiceNotesTranscript'

const props = withDefaults(
  defineProps<{
    turns: VoiceNotesTurn[]
    sessionId: string
    topic?: string
    goals?: string[]
    labelForSpeakerId: (speakerId: number) => string
    editing?: boolean
    editorName?: string
  }>(),
  {
    topic: '',
    goals: () => [],
    editing: false,
    editorName: '',
  }
)

const emit = defineEmits<{
  editTurn: [index: number, text: string]
}>()

const { t } = useLanguage()
const notify = useNotifications()
const reviewRoot = ref<HTMLElement | null>(null)
const tab = ref<FaceChatReviewTab>('minutes')
const template = ref<FaceChatTemplateId>('jiaoyan')
const templateOpen = ref(false)
const query = ref('')
const { drafted, drafting, timelineDrafting, verbatimDrafting, timelineDraft, verbatimDraft } =
  useFaceChatReviewDrafts({
    turns: toRef(props, 'turns'),
    sessionId: toRef(props, 'sessionId'),
    template,
    topic: toRef(props, 'topic'),
    goals: toRef(props, 'goals'),
    labelForSpeakerId: (speakerId) => props.labelForSpeakerId(speakerId),
  })

const tabs: FaceChatReviewTab[] = ['minutes', 'timeline', 'verbatim']
const localMinutes = computed(() =>
  faceChatMinutes(template.value, props.turns, props.labelForSpeakerId)
)
const minutes = computed(() => drafted.value ?? localMinutes.value)
const localTimeline = computed(() => faceChatTimeline(props.turns))
const timeline = computed(() => timelineDraft.value ?? localTimeline.value)
const spokenLines = computed(() => faceChatVerbatimLines(props.turns, props.labelForSpeakerId))
const verbatim = computed(() => {
  const lines = props.editing ? spokenLines.value : (verbatimDraft.value ?? spokenLines.value)
  const needle = query.value.trim().toLowerCase()
  if (!needle) return lines
  return lines.filter(
    (line) =>
      line.text.toLowerCase().includes(needle) || line.speaker.toLowerCase().includes(needle)
  )
})

function tabKey(item: FaceChatReviewTab): string {
  return `mindmate.faceChat.tab.${item}`
}

function pickTemplate(next: FaceChatTemplateId): void {
  template.value = next
  templateOpen.value = false
}

function sectionTitle(titleKey: string, titleText: string): string {
  return titleText || (titleKey ? t(titleKey) : '')
}

function canEditLine(speaker: string): boolean {
  const mine = props.editorName.trim()
  return props.editing && mine.length > 0 && speaker.trim() === mine
}

function onEditLine(turnIndex: number, event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLTextAreaElement)) return
  fitVoiceNotesTextarea(target)
  emit('editTurn', turnIndex, target.value)
}

function fitEditBox(event: Event): void {
  const target = event.target
  if (target instanceof HTMLTextAreaElement) fitVoiceNotesTextarea(target)
}

function fitEditBoxes(): void {
  const root = reviewRoot.value
  if (!root) return
  for (const box of root.querySelectorAll('.mm-face-review__edit')) {
    if (box instanceof HTMLTextAreaElement) fitVoiceNotesTextarea(box)
  }
}

watch(
  () => props.editing,
  (editing) => {
    if (editing) tab.value = 'verbatim'
  }
)

watch(
  () => [props.editing, verbatim.value] as const,
  async () => {
    await nextTick()
    fitEditBoxes()
  }
)

async function exportDiagram(): Promise<void> {
  const spec = mindMapSpecFromFaceMinutes(minutes.value, (section) =>
    sectionTitle(section.titleKey, section.titleText)
  )
  if (!spec) {
    notify.warningKey('mindmate.faceChat.empty')
    return
  }
  try {
    await downloadMindMapMg(spec, faceChatDiagramFilename(minutes.value.title || props.topic))
  } catch {
    notify.warningKey('mindmate.faceChat.diagramFailed')
  }
}

const draftJobs = computed(() => [drafting.value, timelineDrafting.value, verbatimDrafting.value])
const draftDone = computed(() => draftJobs.value.filter((busy) => !busy).length)
const draftWaiting = computed(() => draftDone.value < draftJobs.value.length)

watch(
  () => [draftDone.value, draftWaiting.value] as const,
  ([done, waiting]) => {
    if (!waiting) {
      notify.hideLoading()
      return
    }
    notify.showLoadingKey('mindmate.faceChat.draftWait', {
      done,
      total: draftJobs.value.length,
    })
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  notify.hideLoading()
})
</script>

<template>
  <div
    ref="reviewRoot"
    class="mm-face-review"
  >
    <div
      class="mm-face-review__tabs"
      role="tablist"
    >
      <button
        v-for="item in tabs"
        :key="item"
        type="button"
        role="tab"
        class="mm-face-review__tab"
        :class="{ 'is-on': tab === item }"
        :aria-selected="tab === item"
        @click="tab = item"
      >
        <I18nText :k="tabKey(item)" />
      </button>
    </div>

    <p
      v-if="draftWaiting"
      class="mm-face-review__working"
    >
      <I18nText
        k="mindmate.faceChat.draftWait"
        :params="{ done: draftDone, total: draftJobs.length }"
      />
    </p>

    <div
      v-if="tab === 'minutes'"
      class="mm-face-review__scroll"
    >
      <div class="mm-face-review__template">
        <button
          type="button"
          class="mm-face-review__template-btn"
          @click="exportDiagram"
        >
          <I18nText k="mindmate.faceChat.exportDiagram" />
        </button>
        <button
          type="button"
          class="mm-face-review__template-btn"
          @click="templateOpen = !templateOpen"
        >
          <Sparkles
            :size="14"
            :stroke-width="2"
          />
          <I18nText k="mindmate.faceChat.templateLabel" />
          <I18nText :k="faceChatTemplateLabelKey(template)" />
        </button>
        <ul
          v-if="templateOpen"
          class="mm-face-review__menu"
        >
          <li
            v-for="item in FACE_CHAT_TEMPLATE_IDS"
            :key="item"
          >
            <button
              type="button"
              :class="{ 'is-on': item === template }"
              @click="pickTemplate(item)"
            >
              <I18nText :k="faceChatTemplateLabelKey(item)" />
            </button>
          </li>
        </ul>
      </div>
      <h3 class="mm-face-review__title">{{ minutes.title }}</h3>
      <p
        v-if="minutes.speakers"
        class="mm-face-review__meta"
      >
        <I18nText k="mindmate.faceChat.speakers" />：{{ minutes.speakers }}
      </p>
      <p
        v-if="minutes.summary"
        class="mm-face-review__summary"
      >
        <I18nText k="mindmate.faceChat.summaryLabel" />：{{ minutes.summary }}
      </p>
      <section
        v-for="(section, index) in minutes.sections"
        :key="`${section.titleKey}-${index}`"
        class="mm-face-review__card"
        :class="`is-${section.tone}`"
      >
        <h4>
          <span
            v-if="section.badge"
            class="mm-face-review__index"
            >{{ section.badge }}</span
          >
          {{ sectionTitle(section.titleKey, section.titleText) }}
        </h4>
        <ul v-if="section.bullets.length">
          <li
            v-for="(bullet, bulletIndex) in section.bullets"
            :key="bulletIndex"
          >
            {{ bullet }}
          </li>
        </ul>
        <article
          v-for="(block, blockIndex) in section.blocks"
          :key="`${block.title}-${blockIndex}`"
          class="mm-face-review__sub"
          :class="blockIndex % 2 ? 'is-orange' : 'is-green'"
        >
          <h4>
            <span class="mm-face-review__index">{{ String(blockIndex + 1).padStart(2, '0') }}</span>
            {{ block.title }}
          </h4>
          <ul>
            <li
              v-for="(bullet, bulletIndex) in block.bullets"
              :key="bulletIndex"
            >
              {{ bullet }}
            </li>
          </ul>
        </article>
        <ol
          v-if="section.steps?.length"
          class="mm-face-review__steps"
        >
          <li
            v-for="(step, stepIndex) in section.steps"
            :key="`${step.who}-${stepIndex}`"
          >
            <p class="mm-face-review__when">{{ step.when }}</p>
            <p>
              <strong>{{ step.who }}</strong>
            </p>
            <p v-if="step.text">{{ step.text }}</p>
          </li>
        </ol>
        <ul
          v-if="section.todos?.length"
          class="mm-face-review__todos"
        >
          <li
            v-for="(todo, todoIndex) in section.todos"
            :key="`${todo.owner}-${todoIndex}`"
          >
            {{ todo.text }}
            <span v-if="todo.owner">@{{ todo.owner }}</span>
          </li>
        </ul>
      </section>
    </div>

    <div
      v-else-if="tab === 'timeline'"
      class="mm-face-review__scroll"
    >
      <article
        v-for="card in timeline"
        :key="card.stamp + card.title"
        class="mm-face-review__time"
      >
        <p>
          <span class="mm-face-review__stamp">{{ card.stamp }}</span>
          <strong>{{ card.title }}</strong>
        </p>
        <p v-if="card.body">{{ card.body }}</p>
      </article>
    </div>

    <div
      v-else
      class="mm-face-review__scroll"
    >
      <input
        v-model="query"
        class="mm-face-review__search"
        type="search"
        :placeholder="t('mindmate.faceChat.search')"
      />
      <article
        v-for="(line, index) in verbatim"
        :key="`${line.stamp}-${index}`"
        class="mm-face-review__line"
      >
        <p class="mm-face-review__who">
          <span>{{ line.speaker }}</span>
          <time>{{ line.stamp }}</time>
        </p>
        <textarea
          v-if="canEditLine(line.speaker)"
          class="mm-face-review__edit"
          rows="1"
          :value="line.text"
          @input="fitEditBox"
          @change="onEditLine(line.turnIndex, $event)"
        />
        <p v-else>{{ line.text }}</p>
      </article>
    </div>
  </div>
</template>

<style scoped>
.mm-face-review {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
}

.mm-face-review__tabs {
  display: flex;
  gap: 0.35rem;
  margin-bottom: 0.65rem;
}

.mm-face-review__tab {
  border: 0;
  background: transparent;
  border-radius: 999px;
  padding: 0.28rem 0.7rem;
  font-size: 0.8125rem;
  color: #78716c;
  cursor: pointer;
}

.mm-face-review__tab.is-on {
  background: #e0f2fe;
  color: #0369a1;
  font-weight: 650;
}

.mm-face-review__scroll {
  overflow: auto;
  min-height: 0;
  flex: 1;
  padding-right: 0.2rem;
}

.mm-face-review__template {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem;
  margin-bottom: 0.75rem;
}

.mm-face-review__working {
  margin: 0 0 0.65rem;
  color: #78716c;
  font-size: 0.8125rem;
}

.mm-face-review__template-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  border: 1px solid #d6d3d1;
  border-radius: 999px;
  background: #f5f5f4;
  color: #44403c;
  font-size: 0.8125rem;
  padding: 0.28rem 0.7rem;
  cursor: pointer;
}

.mm-face-review__edit {
  box-sizing: border-box;
  width: 100%;
  min-height: calc(1.5em + 0.8rem);
  border: 1px solid #d6d3d1;
  border-radius: 8px;
  padding: 0.4rem 0.55rem;
  font: inherit;
  line-height: 1.5;
  resize: none;
  overflow: hidden;
  field-sizing: content;
}

.mm-face-review__menu {
  position: absolute;
  z-index: 3;
  top: 1.6rem;
  left: 0;
  margin: 0;
  padding: 0.35rem;
  list-style: none;
  min-width: 14rem;
  background: #fff;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  box-shadow: 0 8px 24px rgba(28, 25, 23, 0.08);
}

.mm-face-review__menu button {
  width: 100%;
  text-align: left;
  border: 0;
  background: transparent;
  border-radius: 8px;
  padding: 0.45rem 0.6rem;
  cursor: pointer;
}

.mm-face-review__menu button.is-on,
.mm-face-review__menu button:hover {
  background: #f5f5f4;
}

.mm-face-review__title {
  margin: 0 0 0.45rem;
  font-size: 1.15rem;
}

.mm-face-review__meta,
.mm-face-review__summary {
  margin: 0 0 0.65rem;
  font-size: 0.875rem;
  line-height: 1.55;
}

.mm-face-review__card {
  margin: 0 0 0.75rem;
  padding: 0.75rem 0.85rem;
  border-radius: 10px;
}

.mm-face-review__card h4 {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  margin: 0 0 0.4rem;
  font-size: 0.92rem;
}

.mm-face-review__card ul {
  margin: 0;
  padding-left: 1.1rem;
}

.mm-face-review__card li + li {
  margin-top: 0.25rem;
}

.mm-face-review__card.is-blue {
  background: #eff6ff;
  color: #1d4ed8;
}

.mm-face-review__card.is-green {
  background: #f0fdf4;
  color: #166534;
}

.mm-face-review__card.is-orange {
  background: #fff7ed;
  color: #9a3412;
}

.mm-face-review__card.is-plain {
  background: transparent;
  color: #292524;
  padding-left: 0;
  padding-right: 0;
}

.mm-face-review__sub {
  margin: 0 0 0.65rem;
  padding: 0.7rem 0.8rem;
  border-radius: 10px;
}

.mm-face-review__sub h4 {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  margin: 0 0 0.35rem;
  font-size: 0.9rem;
}

.mm-face-review__sub ul {
  margin: 0;
  padding-left: 1.1rem;
}

.mm-face-review__sub li + li {
  margin-top: 0.25rem;
}

.mm-face-review__sub.is-green {
  background: #f0fdf4;
  color: #166534;
}

.mm-face-review__sub.is-orange {
  background: #fff7ed;
  color: #9a3412;
}

.mm-face-review__sub.is-orange .mm-face-review__index {
  background: #ea580c;
}

.mm-face-review__steps {
  margin: 0;
  padding: 0 0 0 1rem;
}

.mm-face-review__steps li + li {
  margin-top: 0.65rem;
}

.mm-face-review__steps p {
  margin: 0;
  line-height: 1.45;
}

.mm-face-review__when {
  color: #2563eb;
  font-size: 0.8125rem;
  font-weight: 650;
}

.mm-face-review__todos {
  margin: 0;
  padding-left: 1.1rem;
}

.mm-face-review__todos li + li {
  margin-top: 0.35rem;
}

.mm-face-review__todos span {
  margin-left: 0.25rem;
  color: #2563eb;
}

.mm-face-review__index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 1.5rem;
  height: 1.2rem;
  padding: 0 0.2rem;
  border-radius: 4px;
  background: #16a34a;
  color: #fff;
  font-size: 0.7rem;
}

.mm-face-review__card.is-blue .mm-face-review__index {
  background: #2563eb;
}

.mm-face-review__card.is-orange .mm-face-review__index {
  background: #ea580c;
}

.mm-face-review__time {
  margin: 0 0 0.85rem;
  padding: 0.7rem 0.8rem;
  border: 1px solid #e7e5e4;
  border-radius: 12px;
}

.mm-face-review__time p {
  margin: 0;
  line-height: 1.55;
}

.mm-face-review__time p + p {
  margin-top: 0.35rem;
}

.mm-face-review__stamp {
  margin-right: 0.35rem;
  color: #2563eb;
  font-variant-numeric: tabular-nums;
  font-weight: 650;
}

.mm-face-review__search {
  width: 100%;
  margin-bottom: 0.75rem;
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  padding: 0.45rem 0.8rem;
  font-size: 0.8125rem;
}

.mm-face-review__line {
  margin-bottom: 0.75rem;
}

.mm-face-review__line p {
  margin: 0;
  line-height: 1.5;
}

.mm-face-review__who {
  display: flex;
  gap: 0.45rem;
  color: #78716c;
  font-size: 0.75rem;
  margin-bottom: 0.15rem;
}
</style>
