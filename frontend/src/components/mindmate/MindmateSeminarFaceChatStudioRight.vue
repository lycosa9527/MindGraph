<script setup lang="ts">
/**
 * Right studio pane: generation steps, minutes, timeline, and mind map.
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'

import { Check, ChevronDown, Copy, LayoutTemplate } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import MindmateSeminarFaceChatMindmapChrome from '@/components/mindmate/MindmateSeminarFaceChatMindmapChrome.vue'
import MindmateSeminarFaceChatMinutesBody from '@/components/mindmate/MindmateSeminarFaceChatMinutesBody.vue'
import ShowcaseInlineDiagramPreview from '@/components/showcase/ShowcaseInlineDiagramPreview.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { SeminarSummaryCardModel } from '@/utils/mindmateSeminarCards'
import type { FaceChatMindmapSpec } from '@/utils/seminarFaceChatMindmap'
import {
  type FaceChatGenerateStep,
  type FaceChatStudioTab,
} from '@/utils/seminarFaceChatMinutesView'
import {
  FACE_CHAT_TEMPLATE_IDS,
  type FaceChatMinutesModel,
  type FaceChatTemplateId,
  type FaceChatTimelineCard,
  faceChatTemplateLabelKey,
} from '@/utils/seminarFaceChatReview'

defineProps<{
  tab: FaceChatStudioTab
  minutesBusy: boolean
  drafted: FaceChatMinutesModel | null
  generating: boolean
  percent: number
  steps: FaceChatGenerateStep[]
  template: FaceChatTemplateId
  draft: SeminarSummaryCardModel | null
  canShare: boolean
  timelineCards: FaceChatTimelineCard[]
  mindmapGenerating: boolean
  mindmapFailed: boolean
  mindmapSpec: FaceChatMindmapSpec | null
  turnCount: number
}>()

const emit = defineEmits<{
  'update:tab': [tab: FaceChatStudioTab]
  cancel: []
  retryMinutes: []
  pickTemplate: [template: FaceChatTemplateId]
  copyMinutes: [markdown: boolean]
  send: []
  retryMindmap: []
  fullscreen: []
  openMindmap: []
  bindMapPane: [el: HTMLElement | null]
}>()

const { t } = useLanguage()
const templateOpen = ref(false)
const minutesCopyOpen = ref(false)
const templateRoot = ref<HTMLElement | null>(null)
const minutesCopyRoot = ref<HTMLElement | null>(null)
const mapPane = ref<HTMLElement | null>(null)

function stepLabel(status: 'done' | 'running' | 'queued'): string {
  if (status === 'done') return t('mindmate.faceChat.stepDone')
  if (status === 'running') return t('mindmate.faceChat.stepRunning')
  return t('mindmate.faceChat.stepQueued')
}

function onDocPointer(event: PointerEvent): void {
  const target = event.target
  if (!(target instanceof Node)) return
  if (minutesCopyOpen.value && minutesCopyRoot.value && !minutesCopyRoot.value.contains(target)) {
    minutesCopyOpen.value = false
  }
  if (templateOpen.value && templateRoot.value && !templateRoot.value.contains(target)) {
    templateOpen.value = false
  }
}

function setMapPane(el: unknown): void {
  mapPane.value = el instanceof HTMLElement ? el : null
  emit('bindMapPane', mapPane.value)
}

function pickTemplate(item: FaceChatTemplateId): void {
  templateOpen.value = false
  emit('pickTemplate', item)
}

function copyMinutes(markdown: boolean): void {
  minutesCopyOpen.value = false
  emit('copyMinutes', markdown)
}

onMounted(() => {
  document.addEventListener('pointerdown', onDocPointer)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocPointer)
  emit('bindMapPane', null)
})
</script>

<template>
  <section class="mm-face-studio__right">
    <div
      class="mm-face-studio__tabs"
      role="tablist"
    >
      <button
        type="button"
        role="tab"
        :class="{ 'is-on': tab === 'minutes' }"
        @click="emit('update:tab', 'minutes')"
      >
        <I18nText k="mindmate.faceChat.tab.minutes" />
      </button>
      <button
        type="button"
        role="tab"
        :class="{ 'is-on': tab === 'timeline' }"
        @click="emit('update:tab', 'timeline')"
      >
        <I18nText k="mindmate.faceChat.tab.timeline" />
      </button>
      <button
        type="button"
        role="tab"
        :class="{ 'is-on': tab === 'mindmap' }"
        @click="emit('update:tab', 'mindmap')"
      >
        <I18nText k="mindmate.faceChat.tab.mindmap" />
      </button>
    </div>

    <div
      v-if="tab === 'minutes' && (minutesBusy || !drafted)"
      class="mm-face-studio__generating"
    >
      <div class="mm-face-studio__gen-head">
        <strong><I18nText k="mindmate.faceChat.generatingContent" /></strong>
        <span class="mm-face-studio__badge"><I18nText k="mindmate.faceChat.inProgress" /></span>
        <span class="mm-face-studio__eta">
          <I18nText
            k="mindmate.faceChat.etaSeconds"
            :params="{ n: 10 }"
          />
        </span>
      </div>
      <div
        class="mm-face-studio__ring"
        :style="{ '--p': `${percent}%` }"
      >
        <strong>{{ percent }}%</strong>
        <span><I18nText k="mindmate.faceChat.generatingNow" /></span>
      </div>
      <p class="mm-face-studio__hint"><I18nText k="mindmate.faceChat.generatingHint" /></p>
      <ul class="mm-face-studio__steps">
        <li
          v-for="step in steps"
          :key="step.id"
        >
          <Check
            v-if="step.status === 'done'"
            :size="14"
            :stroke-width="2.4"
          />
          <span
            v-else
            class="mm-face-studio__dot"
            :class="`is-${step.status}`"
          />
          <span><I18nText :k="`mindmate.faceChat.step.${step.id}`" /></span>
          <em :class="`is-${step.status}`">{{ stepLabel(step.status) }}</em>
        </li>
      </ul>
      <div class="mm-face-studio__skeleton" />
      <div class="mm-face-studio__skeleton is-short" />
      <div class="mm-face-studio__gen-foot">
        <span><I18nText k="mindmate.faceChat.generateReadyHint" /></span>
        <div class="mm-face-studio__foot-actions">
          <button
            v-if="generating"
            type="button"
            class="mm-face-studio__ghost"
            @click="emit('cancel')"
          >
            <I18nText k="mindmate.faceChat.cancelGenerate" />
          </button>
          <button
            v-else-if="!minutesBusy"
            type="button"
            class="mm-face-studio__primary"
            @click="emit('retryMinutes')"
          >
            <I18nText k="mindmate.faceChat.retryGenerate" />
          </button>
        </div>
      </div>
    </div>

    <div
      v-else-if="tab === 'minutes' && drafted"
      class="mm-face-studio__minutes"
    >
      <div class="mm-face-studio__minutes-head">
        <div
          ref="templateRoot"
          class="mm-face-studio__template"
        >
          <button
            type="button"
            class="mm-face-studio__template-btn"
            :aria-expanded="templateOpen"
            :aria-label="t('mindmate.faceChat.switchTemplate')"
            @click="templateOpen = !templateOpen"
          >
            <LayoutTemplate
              :size="13"
              :stroke-width="2.1"
            />
            <span
              ><I18nText
                :k="faceChatTemplateLabelKey(template)"
                primary-only
                dense
            /></span>
            <ChevronDown
              :size="12"
              :stroke-width="2.2"
            />
          </button>
          <div
            v-if="templateOpen"
            class="mm-face-studio__menu"
          >
            <button
              v-for="item in FACE_CHAT_TEMPLATE_IDS"
              :key="item"
              type="button"
              :class="{ 'is-on': item === template }"
              @click="pickTemplate(item)"
            >
              <I18nText :k="faceChatTemplateLabelKey(item)" />
            </button>
          </div>
        </div>
        <div
          ref="minutesCopyRoot"
          class="mm-face-studio__pane-tools"
        >
          <button
            type="button"
            class="mm-face-studio__icon"
            :aria-label="t('mindmate.faceChat.copyMinutes')"
            :title="t('mindmate.faceChat.copyMinutes')"
            :aria-expanded="minutesCopyOpen"
            @click="minutesCopyOpen = !minutesCopyOpen"
          >
            <Copy
              :size="15"
              :stroke-width="2"
            />
          </button>
          <div
            v-if="minutesCopyOpen"
            class="mm-face-studio__menu"
          >
            <button
              type="button"
              @click="copyMinutes(false)"
            >
              <I18nText k="mindmate.faceChat.copyPlain" />
            </button>
            <button
              type="button"
              @click="copyMinutes(true)"
            >
              <I18nText k="mindmate.faceChat.copyMarkdown" />
            </button>
          </div>
        </div>
      </div>
      <MindmateSeminarFaceChatMinutesBody :minutes="drafted" />
      <section
        v-if="draft?.quotes.length"
        class="mm-face-studio__quotes"
      >
        <h3><I18nText k="mindmate.faceChat.keyQuotes" /></h3>
        <blockquote
          v-for="(quote, index) in draft.quotes"
          :key="`q-${index}`"
        >
          {{ quote }}
        </blockquote>
      </section>
      <div class="mm-face-studio__minutes-foot">
        <span><I18nText k="mindmate.faceChat.aiDisclaimer" /></span>
        <div
          v-if="canShare"
          class="mm-face-studio__foot-actions"
        >
          <button
            type="button"
            class="mm-face-studio__ghost"
            :disabled="!draft"
            @click="emit('send')"
          >
            <I18nText k="mindmate.summary.send" />
          </button>
        </div>
      </div>
    </div>

    <div
      v-else-if="tab === 'timeline'"
      class="mm-face-studio__timeline"
    >
      <article
        v-for="card in timelineCards"
        :key="card.stamp + card.title"
        class="mm-face-studio__time"
      >
        <p>
          <span>{{ card.stamp }}</span>
          <strong>{{ card.title }}</strong>
        </p>
        <p v-if="card.body">{{ card.body }}</p>
      </article>
    </div>

    <div
      v-else
      class="mm-face-studio__map-pane"
    >
      <p
        v-if="mindmapGenerating"
        class="mm-face-studio__map-status"
      >
        <I18nText k="mindmate.faceChat.mindmapGenerating" />
      </p>
      <div
        v-else-if="mindmapFailed || !mindmapSpec"
        class="mm-face-studio__map-status"
      >
        <p>
          <I18nText
            :k="turnCount ? 'mindmate.faceChat.mindmapFailed' : 'mindmate.faceChat.mindmapEmpty'"
          />
        </p>
        <button
          type="button"
          class="mm-face-studio__primary"
          @click="emit('retryMindmap')"
        >
          <I18nText k="mindmate.faceChat.retryGenerate" />
        </button>
      </div>
      <div
        v-else
        :ref="setMapPane"
        class="mm-face-studio__map-stage"
      >
        <ShowcaseInlineDiagramPreview
          :spec="mindmapSpec.spec"
          :diagram-type="mindmapSpec.diagramType"
          browse
          tight-fit
          empty-label-key="mindmate.faceChat.mindmapFailed"
        >
          <template #chrome>
            <MindmateSeminarFaceChatMindmapChrome
              @fullscreen="emit('fullscreen')"
              @open="emit('openMindmap')"
            />
          </template>
        </ShowcaseInlineDiagramPreview>
      </div>
    </div>
  </section>
</template>
