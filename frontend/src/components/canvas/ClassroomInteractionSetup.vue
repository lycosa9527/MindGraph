<script setup lang="ts">
/**
 * Left side of the classroom studio: lesson title and the confirmation card.
 */
import { computed, ref } from 'vue'

import { useVueFlow } from '@vue-flow/core'

import { storeToRefs } from 'pinia'

import { ArrowLeft, Check, RefreshCw } from '@lucide/vue'

import ClassroomInteractionPlan from '@/components/canvas/ClassroomInteractionPlan.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  type SceneMeasure,
  applyRenderedLook,
  classroomLessonGenerateError,
  classroomLessonGenerateState,
  classroomLessonKind,
  classroomLessonStage,
  classroomLessonSubject,
  classroomLessonSubjectCustom,
  classroomLessonTitle,
  closeClassroomInteraction,
  sceneFromDiagram,
} from '@/composables/mindMap/classroomInteraction'
import { generateClassroomLessonWithModel } from '@/composables/mindMap/classroomLessonGenerate'
import { EDITOR_DIAGRAM_VUE_FLOW_ID, useDiagramStore } from '@/stores'

const { t, currentLanguage } = useLanguage()
const diagramStore = useDiagramStore()
const { data } = storeToRefs(diagramStore)
const { nodes: flowNodes } = useVueFlow(EDITOR_DIAGRAM_VUE_FLOW_ID)

const stages = [
  { id: 'primary', label: 'canvas.toolbar.educationStagePrimary' },
  { id: 'middle', label: 'canvas.toolbar.educationStageMiddle' },
  { id: 'high', label: 'canvas.toolbar.educationStageHigh' },
  { id: 'university', label: 'canvas.toolbar.educationStageUniversity' },
]

const subjects = [
  'chinese',
  'math',
  'english',
  'physics',
  'chemistry',
  'biology',
  'history',
  'geography',
  'politics',
  'it',
  'cross',
  'other',
] as const

const lessonKinds = ['new', 'review', 'practice', 'commentary', 'lab'] as const
const step = ref<'info' | 'plan'>('info')

const title = computed(() => {
  const topic = data.value?.nodes.find((node) => node.id === 'topic')?.text ?? ''
  return classroomLessonTitle(
    topic,
    t('canvas.classroomInteraction.untitledTopic'),
    t('canvas.classroomInteraction.lessonMark')
  )
})

function pickStage(id: string): void {
  classroomLessonStage.value = id
}

function pickLessonKind(id: string): void {
  classroomLessonKind.value = id
}

function optionLabel(prefix: string, id: string): string {
  return id ? t(`${prefix}${id}`) : ''
}

function collectMeasures(): Map<string, SceneMeasure> {
  const measured = new Map<string, SceneMeasure>()
  for (const node of flowNodes.value) {
    const width = node.dimensions?.width ?? node.measured?.width
    const height = node.dimensions?.height ?? node.measured?.height
    if (!width || !height) continue
    measured.set(String(node.id), {
      x: node.position.x,
      y: node.position.y,
      w: width,
      h: height,
    })
  }
  return measured
}

async function generatePage(): Promise<void> {
  const subjectId = classroomLessonSubject.value
  await generateClassroomLessonWithModel(
    data.value?.nodes ?? [],
    data.value?.connections ?? [],
    collectMeasures(),
    data.value?._mindmap_diagram_style,
    document.querySelector('.canvas-page--classroom-interaction .vue-flow'),
    {
      copy: {
        pageTitle: title.value,
        slides: t('canvas.classroomInteraction.slides'),
        blanks: t('canvas.classroomInteraction.blanks'),
        drag: t('canvas.classroomInteraction.drag'),
        overview: t('canvas.classroomInteraction.overview'),
        prev: t('canvas.classroomInteraction.prev'),
        next: t('canvas.classroomInteraction.next'),
        check: t('canvas.classroomInteraction.check'),
        reveal: t('canvas.classroomInteraction.reveal'),
        reset: t('canvas.classroomInteraction.reset'),
        correct: t('canvas.classroomInteraction.correct'),
        tryAgain: t('canvas.classroomInteraction.tryAgain'),
        dropHint: t('canvas.classroomInteraction.dropHint'),
        typeHint: t('canvas.classroomInteraction.typeHint'),
        needBranches: t('canvas.classroomInteraction.needBranches'),
        voiceOn: t('canvas.classroomInteraction.voiceOn'),
        voiceOff: t('canvas.classroomInteraction.voiceOff'),
        replay: t('canvas.classroomInteraction.replay'),
        centerLead: t('canvas.classroomInteraction.centerLead'),
        branchLead: t('canvas.classroomInteraction.branchLead'),
      },
      untitled: t('canvas.classroomInteraction.untitledTopic'),
      lessonMark: t('canvas.classroomInteraction.lessonMark'),
      stage: optionLabel('canvas.toolbar.educationStage', stageKey(classroomLessonStage.value)),
      subject:
        subjectId === 'other'
          ? classroomLessonSubjectCustom.value.trim()
          : optionLabel('canvas.classroomInteraction.subject.', subjectId),
      subjectCustom: t('canvas.classroomInteraction.subject.other'),
      lessonKind: optionLabel('canvas.classroomInteraction.lessonKind.', classroomLessonKind.value),
      guide: t('canvas.classroomInteraction.activity.guide'),
      sheet: t('canvas.classroomInteraction.activity.sheet'),
      quiz: t('canvas.classroomInteraction.activity.quiz'),
      draw: t('canvas.classroomInteraction.activity.draw'),
      drawHint: t('canvas.classroomInteraction.activity.drawHint'),
      spark: t('canvas.classroomInteraction.activity.spark'),
      sparkHint: t('canvas.classroomInteraction.activity.sparkHint'),
      compare: t('canvas.classroomInteraction.activity.compare'),
      compareHint: t('canvas.classroomInteraction.activity.compareHint'),
      refine: t('canvas.classroomInteraction.activity.refine'),
      refineHint: t('canvas.classroomInteraction.activity.refineHint'),
      scoreLabel: t('canvas.classroomInteraction.scoreLabel'),
      levelHigh: t('canvas.classroomInteraction.levelHigh'),
      levelMid: t('canvas.classroomInteraction.levelMid'),
      levelLow: t('canvas.classroomInteraction.levelLow'),
      commentOk: t('canvas.classroomInteraction.commentOk'),
      commentBad: t('canvas.classroomInteraction.commentBad'),
    },
    currentLanguage.value
  )
}

function measuredScene(): ReturnType<typeof sceneFromDiagram> {
  const scene = sceneFromDiagram(
    data.value?.nodes ?? [],
    data.value?.connections ?? [],
    collectMeasures(),
    data.value?._mindmap_diagram_style
  )
  const root = document.querySelector('.canvas-page--classroom-interaction .vue-flow')
  if (root) applyRenderedLook(scene, root)
  return scene
}

const mapPreview = computed(() => {
  const scene = measuredScene()
  if (scene.nodes.length === 0) return null
  const xs = scene.nodes.flatMap((node) => [node.x, node.x + node.w])
  const ys = scene.nodes.flatMap((node) => [node.y, node.y + node.h])
  for (const edge of scene.edges) {
    const nums = edge.d.match(/-?\d*\.?\d+/g) ?? []
    for (let index = 0; index + 1 < nums.length; index += 2) {
      xs.push(Number(nums[index]))
      ys.push(Number(nums[index + 1]))
    }
  }
  const minX = Math.min(...xs) - 20
  const minY = Math.min(...ys) - 20
  const width = Math.max(...xs) - minX + 20
  const height = Math.max(...ys) - minY + 20
  return {
    nodes: scene.nodes,
    edges: scene.edges.filter((edge) => edge.d),
    viewBox: `${minX} ${minY} ${Math.max(width, 1)} ${Math.max(height, 1)}`,
  }
})

function shortLabel(text: string): string {
  const value = text.trim()
  return value.length > 14 ? `${value.slice(0, 13)}…` : value
}

function stageKey(id: string): string {
  if (id === 'primary') return 'Primary'
  if (id === 'middle') return 'Middle'
  if (id === 'high') return 'High'
  if (id === 'university') return 'University'
  return ''
}
</script>

<template>
  <section
    class="classroom-interaction-setup"
    :aria-label="title"
  >
    <header class="classroom-interaction-setup__bar">
      <button
        type="button"
        class="classroom-interaction-setup__back"
        @click="closeClassroomInteraction"
      >
        <ArrowLeft class="h-4 w-4" />
        <I18nText k="canvas.classroomInteraction.back" />
      </button>
      <h1>{{ title }}</h1>
    </header>

    <div class="classroom-interaction-setup__body">
      <article class="classroom-interaction-setup__card">
        <nav
          class="classroom-interaction-setup__steps"
          :aria-label="t('canvas.classroomInteraction.confirmTitle')"
        >
          <button
            type="button"
            :class="{ 'is-on': step === 'info', 'is-done': step === 'plan' }"
            @click="step = 'info'"
          >
            <span class="classroom-interaction-setup__step-index">
              <Check
                v-if="step === 'plan'"
                class="h-3 w-3"
              />
              <template v-else>1</template>
            </span>
            <I18nText k="canvas.classroomInteraction.basicInfo" />
          </button>
          <i class="classroom-interaction-setup__step-line" />
          <button
            type="button"
            :class="{ 'is-on': step === 'plan' }"
            @click="step = 'plan'"
          >
            <span class="classroom-interaction-setup__step-index">2</span>
            <I18nText k="canvas.classroomInteraction.planTitle" />
          </button>
          <span class="classroom-interaction-setup__progress">
            <i><b :style="{ width: step === 'info' ? '50%' : '100%' }" /></i>
            {{ step === 'info' ? '1/2' : '2/2' }}
          </span>
        </nav>

        <div class="classroom-interaction-setup__sheet">
          <template v-if="step === 'info'">
            <div class="classroom-interaction-setup__question">
              <div class="classroom-interaction-setup__map-head">
                <h3>
                  <I18nText k="canvas.classroomInteraction.targetMap" />
                </h3>
                <button
                  type="button"
                  class="classroom-interaction-setup__swap"
                  @click="closeClassroomInteraction"
                >
                  <RefreshCw class="h-3.5 w-3.5" />
                  <I18nText k="canvas.classroomInteraction.changeMap" />
                </button>
              </div>
              <div
                v-if="mapPreview"
                class="classroom-interaction-setup__map"
                role="img"
                :aria-label="t('canvas.classroomInteraction.targetMap')"
              >
                <svg
                  :viewBox="mapPreview.viewBox"
                  preserveAspectRatio="xMidYMid meet"
                >
                  <path
                    v-for="(edge, index) in mapPreview.edges"
                    :key="`${edge.source}-${edge.target}-${index}`"
                    :d="edge.d"
                    fill="none"
                    :stroke="edge.color"
                    :stroke-width="edge.width"
                    :stroke-linecap="edge.linecap"
                    :opacity="edge.opacity"
                  />
                  <g
                    v-for="node in mapPreview.nodes"
                    :key="node.id"
                  >
                    <rect
                      :x="node.x"
                      :y="node.y"
                      :width="node.w"
                      :height="node.h"
                      :rx="Math.min(node.radius, node.h / 2)"
                      :fill="node.fill"
                      :stroke="node.border"
                      :stroke-width="node.borderWidth"
                    />
                    <text
                      :x="node.x + node.w / 2"
                      :y="node.y + node.h / 2"
                      text-anchor="middle"
                      dominant-baseline="central"
                      :fill="node.color"
                      :font-size="Math.min(node.fontSize, node.h * 0.42)"
                      :font-weight="node.fontWeight"
                    >
                      {{ shortLabel(node.text) }}
                    </text>
                  </g>
                </svg>
              </div>
            </div>

            <div class="classroom-interaction-setup__question">
              <h3>
                <I18nText k="canvas.classroomInteraction.stage" />
              </h3>
              <div
                class="classroom-interaction-setup__options"
                role="radiogroup"
                :aria-label="t('canvas.classroomInteraction.stage')"
              >
                <button
                  v-for="stage in stages"
                  :key="stage.id"
                  type="button"
                  role="radio"
                  :aria-checked="classroomLessonStage === stage.id"
                  :class="{ 'is-on': classroomLessonStage === stage.id }"
                  @click="pickStage(stage.id)"
                >
                  <I18nText :k="stage.label" />
                </button>
              </div>
            </div>

            <div class="classroom-interaction-setup__question">
              <h3>
                <I18nText k="canvas.classroomInteraction.subject" />
              </h3>
              <label class="classroom-interaction-setup__field">
                <select
                  v-model="classroomLessonSubject"
                  :aria-label="t('canvas.classroomInteraction.subject')"
                >
                  <option value="">
                    {{ t('canvas.classroomInteraction.subjectPlaceholder') }}
                  </option>
                  <option
                    v-for="subject in subjects"
                    :key="subject"
                    :value="subject"
                  >
                    {{ t(`canvas.classroomInteraction.subject.${subject}`) }}
                  </option>
                </select>
              </label>
              <input
                v-if="classroomLessonSubject === 'other'"
                v-model="classroomLessonSubjectCustom"
                class="classroom-interaction-setup__custom"
                type="text"
                :placeholder="t('canvas.classroomInteraction.subjectCustom')"
                :aria-label="t('canvas.classroomInteraction.subjectCustom')"
              />
            </div>

            <div class="classroom-interaction-setup__question">
              <h3>
                <I18nText k="canvas.classroomInteraction.lessonKind" />
              </h3>
              <div
                class="classroom-interaction-setup__options"
                role="radiogroup"
                :aria-label="t('canvas.classroomInteraction.lessonKind')"
              >
                <button
                  v-for="kind in lessonKinds"
                  :key="kind"
                  type="button"
                  role="radio"
                  :aria-checked="classroomLessonKind === kind"
                  :class="{ 'is-on': classroomLessonKind === kind }"
                  @click="pickLessonKind(kind)"
                >
                  <I18nText :k="`canvas.classroomInteraction.lessonKind.${kind}`" />
                </button>
              </div>
            </div>
          </template>
          <ClassroomInteractionPlan v-else />
        </div>
      </article>
    </div>
    <div class="classroom-interaction-setup__footer">
      <button
        v-if="step === 'plan'"
        type="button"
        class="classroom-interaction-setup__secondary"
        @click="step = 'info'"
      >
        <I18nText k="canvas.classroomInteraction.prevStep" />
      </button>
      <button
        v-if="step === 'info'"
        type="button"
        class="classroom-interaction-setup__generate"
        @click="step = 'plan'"
      >
        <I18nText k="canvas.classroomInteraction.nextStep" />
      </button>
      <button
        v-else
        type="button"
        class="classroom-interaction-setup__generate"
        :disabled="classroomLessonGenerateState === 'generating'"
        @click="generatePage"
      >
        <I18nText
          :k="
            classroomLessonGenerateState === 'generating'
              ? 'canvas.classroomInteraction.generating'
              : 'canvas.classroomInteraction.generate'
          "
        />
      </button>
      <p
        v-if="classroomLessonGenerateError"
        class="classroom-interaction-setup__error"
      >
        {{ classroomLessonGenerateError }}
      </p>
    </div>
  </section>
</template>

<style scoped>
.classroom-interaction-setup {
  position: absolute;
  inset: 0;
  z-index: 6;
  display: flex;
  min-height: 0;
  flex-direction: column;
  background: #fff;
  color: #111827;
}
.classroom-interaction-setup__bar {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 56px;
  padding: 12px 16px 8px;
}
.classroom-interaction-setup__back {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 4px;
  border: 0;
  background: transparent;
  color: #44403c;
  font: inherit;
  font-size: 14px;
  cursor: pointer;
}
.classroom-interaction-setup__bar h1 {
  margin: 0;
  min-width: 0;
  overflow: hidden;
  font-size: 18px;
  font-weight: 700;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.classroom-interaction-setup__body {
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  overflow: hidden;
}
.classroom-interaction-setup__footer {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 12px;
  padding: 12px 16px 16px;
  border-top: 1px solid #eef0f3;
  background: #fff;
}
.classroom-interaction-setup__error {
  flex: 1 0 100%;
  margin: 0;
  color: #b91c1c;
  font-size: 13px;
  line-height: 1.4;
}
.classroom-interaction-setup__card {
  display: flex;
  min-height: 0;
  flex: 1;
  flex-direction: column;
  background: #fff;
}
.classroom-interaction-setup__sheet {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 18px 16px 8px;
}
.classroom-interaction-setup__steps {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  background: linear-gradient(180deg, #eefbf6 0%, #f7fdfb 100%);
  border-bottom: 1px solid #e7f3ec;
}
.classroom-interaction-setup__steps button {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
  border: 0;
  background: transparent;
  color: #9ca3af;
  font: inherit;
  font-size: 14px;
  font-weight: 650;
  padding: 0;
  white-space: nowrap;
  cursor: pointer;
}
.classroom-interaction-setup__steps button.is-on,
.classroom-interaction-setup__steps button.is-done {
  color: #111827;
}
.classroom-interaction-setup__step-index {
  display: inline-flex;
  width: 22px;
  height: 22px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: #e5e7eb;
  color: #6b7280;
  font-size: 12px;
  font-weight: 700;
}
.classroom-interaction-setup__steps button.is-on .classroom-interaction-setup__step-index,
.classroom-interaction-setup__steps button.is-done .classroom-interaction-setup__step-index {
  background: #2563eb;
  color: #fff;
}
.classroom-interaction-setup__step-line {
  width: 28px;
  height: 1px;
  flex: 0 0 auto;
  background: #d1d5db;
}
.classroom-interaction-setup__progress {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  color: #2563eb;
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
}
.classroom-interaction-setup__progress i {
  display: block;
  width: 72px;
  height: 4px;
  overflow: hidden;
  border-radius: 999px;
  background: #dbeafe;
}
.classroom-interaction-setup__progress b {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: #2563eb;
}
.classroom-interaction-setup__question {
  margin-top: 22px;
}
.classroom-interaction-setup__question:first-child {
  margin-top: 0;
}
.classroom-interaction-setup__question h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
}
.classroom-interaction-setup__question p {
  margin: 4px 0 8px;
  color: #78716c;
  font-size: 13px;
  line-height: 1.45;
}
.classroom-interaction-setup__map-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.classroom-interaction-setup__swap {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid #e5e7eb;
  border-radius: 999px;
  background: #fff;
  color: #4b5563;
  font: inherit;
  font-size: 13px;
  padding: 4px 10px;
  cursor: pointer;
}
.classroom-interaction-setup__options {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 12px;
}
.classroom-interaction-setup__options button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 72px;
  border: 1px solid #e5e7eb;
  background: #fff;
  color: #374151;
  font: inherit;
  font-size: 14px;
  line-height: 1.4;
  cursor: pointer;
  padding: 10px 16px;
  border-radius: 12px;
}
.classroom-interaction-setup__options button.is-on {
  border-color: #60a5fa;
  background: #eff6ff;
  color: #1d4ed8;
  font-weight: 650;
}
.classroom-interaction-setup__field,
.classroom-interaction-setup__custom {
  display: block;
  width: 100%;
}
.classroom-interaction-setup__field {
  margin-top: 8px;
}
.classroom-interaction-setup__field select,
.classroom-interaction-setup__custom {
  width: 100%;
  margin-top: 4px;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  background: #fff;
  color: #111827;
  font: inherit;
  font-size: 14px;
  padding: 12px 14px;
  outline: none;
}
.classroom-interaction-setup__field select {
  appearance: none;
  padding-right: 36px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2378716c' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 12px center;
  cursor: pointer;
}
.classroom-interaction-setup__field select:focus,
.classroom-interaction-setup__custom:focus {
  border-color: #93c5fd;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.16);
}
.classroom-interaction-setup__generate,
.classroom-interaction-setup__secondary {
  border-radius: 12px;
  font: inherit;
  font-size: 15px;
  font-weight: 700;
  padding: 12px 16px;
  cursor: pointer;
}
.classroom-interaction-setup__generate {
  flex: 1;
  border: 0;
  background: #2563eb;
  color: #fff;
}
.classroom-interaction-setup__generate:hover {
  background: #1d4ed8;
}
.classroom-interaction-setup__generate:disabled {
  opacity: 0.65;
  cursor: progress;
}
.classroom-interaction-setup__secondary {
  flex: 0 0 auto;
  min-width: 96px;
  border: 1px solid #e5e7eb;
  background: #fff;
  color: #374151;
}
.classroom-interaction-setup__map {
  height: 196px;
  margin-top: 12px;
  overflow: hidden;
  border-radius: 16px;
  background: #f8fafc;
}
.classroom-interaction-setup__map svg {
  display: block;
  width: 100%;
  height: 100%;
}
</style>
