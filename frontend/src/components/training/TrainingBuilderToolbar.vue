<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { ElButton, ElCheckbox } from 'element-plus'

import {
  AppWindow,
  ArrowUpRight,
  Eraser,
  Image,
  Layers,
  PanelsTopLeft,
  Repeat,
  ShieldCheck,
  Smile,
  Sun,
  Type,
  UserRound,
  Users,
  Waypoints,
} from '@lucide/vue'

import AdminSwissSegmented from '@/components/admin/swiss/AdminSwissSegmented.vue'
import TrainingArrowPicker from '@/components/training/TrainingArrowPicker.vue'
import TrainingBuilderAnimSync from '@/components/training/TrainingBuilderAnimSync.vue'
import TrainingBuilderEditBar from '@/components/training/TrainingBuilderEditBar.vue'
import TrainingBuilderFullCanvasToggle from '@/components/training/TrainingBuilderFullCanvasToggle.vue'
import TrainingBuilderLayoutPicker from '@/components/training/TrainingBuilderLayoutPicker.vue'
import TrainingBuilderLibraryPicker from '@/components/training/TrainingBuilderLibraryPicker.vue'
import TrainingBuilderMascotField from '@/components/training/TrainingBuilderMascotField.vue'
import TrainingBuilderPickButton from '@/components/training/TrainingBuilderPickButton.vue'
import TrainingBuilderRibbonBar from '@/components/training/TrainingBuilderRibbonBar.vue'
import TrainingBuilderRibbonCommands from '@/components/training/TrainingBuilderRibbonCommands.vue'
import TrainingBuilderRibbonExtras from '@/components/training/TrainingBuilderRibbonExtras.vue'
import TrainingEmojiPicker from '@/components/training/TrainingEmojiPicker.vue'
import TrainingInsertObjects from '@/components/training/TrainingInsertObjects.vue'
import TrainingRolePicker from '@/components/training/TrainingRolePicker.vue'
import TrainingSlideBackgroundPicker from '@/components/training/TrainingSlideBackgroundPicker.vue'
import TrainingTopicOptionsPanel from '@/components/training/TrainingTopicOptionsPanel.vue'
import TrainingTransitionPane from '@/components/training/TrainingTransitionPane.vue'
import { swissGlassConfirm, useLanguage } from '@/composables'
import {
  BUILDER_CANVAS_TOOLS_TARGET,
  builderCanvasRibbonHosted,
  builderFullCanvas,
  builderRibbonToolOwner,
} from '@/composables/training/builderCanvasRibbon'
import { stepSpotlight } from '@/composables/training/trainingBuilderSteps'
import { stepOffersFullCanvas } from '@/composables/training/trainingFullCanvas'
import {
  clampSpotlightScale,
  spotlightRadius,
  spotlightShape,
} from '@/composables/training/trainingOverlayDrag'
import { stepHasDiagramTopics } from '@/composables/training/trainingTopicOptions'
import { useBuilderSlideModule } from '@/composables/training/useBuilderSlideModule'
import type { TrainingBuilderPublishState } from '@/composables/training/useTrainingBuilderPublish'
import { BUILDER_RIBBON_TABS, type BuilderRibbonTab } from '@/config/trainingBuilderRibbon'
import type { InsertShapeForm } from '@/config/trainingInsert'
import type { TrainingArrowColor, TrainingArrowLine } from '@/config/trainingMarkPalettes'
import type { TrainingPageKey } from '@/config/trainingPages'
import { useFeatureFlagsStore } from '@/stores/featureFlags'
import type {
  TrainingCourseStep,
  TrainingInsertField,
  TrainingRoleDepth,
  TrainingSlideTransition,
  TrainingSpotlightShape,
} from '@/types/training'
import { isTrainingBuilderPath } from '@/utils/trainingClient'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const route = useRoute()
const inCourseBuilder = computed(() => isTrainingBuilderPath(route.path))
const showCourseTools = computed(
  () =>
    inCourseBuilder.value &&
    (builderFullCanvas.value ||
      !builderCanvasRibbonHosted.value ||
      builderRibbonToolOwner.value === 'course')
)
const showCanvasTools = computed(
  () =>
    inCourseBuilder.value &&
    !builderFullCanvas.value &&
    builderCanvasRibbonHosted.value &&
    builderRibbonToolOwner.value === 'canvas'
)

const props = withDefaults(
  defineProps<{
    step: TrainingCourseStep
    selectedId?: string | null
    saveLabel?: string
    saveTone?: 'saving' | 'dirty' | 'saved' | 'error'
    publishState?: TrainingBuilderPublishState
    animPane?: boolean
  }>(),
  {
    saveLabel: '',
    saveTone: 'saved',
    publishState: 'draft',
    animPane: false,
  }
)

const emit = defineEmits<{
  page: [key: TrainingPageKey | 'blank']
  text: []
  emoji: [glyph: string]
  insertShape: [form: InsertShapeForm]
  insertTable: [size: { rows: number; cols: number }]
  insertField: [field: TrainingInsertField]
  insertComment: []
  arrow: [opts: { color: TrainingArrowColor; line: TrainingArrowLine }]
  spotlight: []
  role: [role: string]
  roleAsset: [file: { id: string; url: string }]
  image: [file: File]
  awake: []
  save: []
  publish: []
  info: []
  preview: []
  transition: [value: TrainingSlideTransition | null]
  transitionPreview: []
  transitionAll: []
  animPane: [open: boolean]
}>()

const { t } = useLanguage()
const flags = useFeatureFlagsStore()
const showVod = computed(() => flags.getFeatureVod())
const {
  isCanvas,
  showDiagrams,
  moduleValue,
  moduleOptions,
  modalOptions,
  diagramValue,
  diagramOptions,
  moduleChange,
  applyModal,
  applyDiagram,
} = useBuilderSlideModule(() => props.step)

onMounted(() => {
  if (!flags.hasLiveFeatureFlags()) void flags.fetchFlags()
})

const offersFullCanvas = computed(() => stepOffersFullCanvas(props.step))
const offersTopics = computed(() => stepHasDiagramTopics(props.step))
const roleDepth = ref<TrainingRoleDepth>('front')
const ribbonTab = ref<BuilderRibbonTab>('slide')
const emojiOpen = ref(false)
const arrowOpen = ref(false)
const spotOpen = ref(false)
const roleOpen = ref(false)
const spotlight = computed(() => stepSpotlight(props.step))
const spotShape = computed({
  get: (): TrainingSpotlightShape => spotlightShape(spotlight.value),
  set: (shape: TrainingSpotlightShape) => {
    const overlay = spotlight.value
    if (overlay) overlay.shape = shape
  },
})
const spotShapeOptions = computed(() => [
  {
    value: 'circle' as const,
    label: t('training.builder.spotlightCircle'),
    labelKey: 'training.builder.spotlightCircle',
  },
  {
    value: 'rect' as const,
    label: t('training.builder.spotlightRect'),
    labelKey: 'training.builder.spotlightRect',
  },
])

function onModal(value: string): void {
  emit('awake')
  applyModal(value)
}

function addTextBubble(): void {
  emit('awake')
  emit('text')
}

function onInsertShape(form: InsertShapeForm): void {
  emit('awake')
  emit('insertShape', form)
}

function onInsertTable(size: { rows: number; cols: number }): void {
  emit('awake')
  emit('insertTable', size)
}

function onInsertField(field: TrainingInsertField): void {
  emit('awake')
  emit('insertField', field)
}

function onInsertComment(): void {
  emit('awake')
  emit('insertComment')
}

function onPage(value: string): void {
  const next = moduleChange(value)
  if (!next) return
  emit('awake')
  emit('page', next)
}

function onDiagram(value: string): void {
  emit('awake')
  applyDiagram(value)
}

async function onMandatory(value: boolean | string | number): Promise<void> {
  const next = Boolean(value)
  if (!next) {
    assignTrainingStepField(props.step, 'mandatory', false)
    return
  }
  if (props.step.mandatory) return
  try {
    await swissGlassConfirm(
      String(t('training.builder.mandatoryConfirm')),
      String(t('training.builder.mandatory')),
      { type: 'warning' }
    )
    assignTrainingStepField(props.step, 'mandatory', true)
  } catch {
    assignTrainingStepField(props.step, 'mandatory', false)
  }
}

async function onAlwaysPlay(value: boolean | string | number): Promise<void> {
  const next = Boolean(value)
  if (!next) {
    assignTrainingStepField(props.step, 'always_play', false)
    return
  }
  if (props.step.always_play) return
  try {
    await swissGlassConfirm(
      String(t('training.builder.alwaysPlayConfirm')),
      String(t('training.builder.alwaysPlay')),
      { type: 'warning' }
    )
    assignTrainingStepField(props.step, 'always_play', true)
  } catch {
    assignTrainingStepField(props.step, 'always_play', false)
  }
}

function onImage(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) emit('image', file)
  input.value = ''
}

function onVodVideo(id: string | null): void {
  assignTrainingStepField(props.step, 'vod_media_id', id)
  if (id) return
  assignTrainingStepField(props.step, 'vod_autoplay', false)
  assignTrainingStepField(props.step, 'vod_width', null)
  assignTrainingStepField(props.step, 'vod_height', null)
}

function onPullUsers(value: boolean | string | number): void {
  assignTrainingStepField(props.step, 'pull_users', Boolean(value))
}

function onVodAutoplay(value: boolean): void {
  assignTrainingStepField(props.step, 'vod_autoplay', value)
}

function pickEmoji(glyph: string): void {
  emit('awake')
  emit('emoji', glyph)
  emojiOpen.value = false
}

function pickArrow(opts: { color: TrainingArrowColor; line: TrainingArrowLine }): void {
  emit('awake')
  emit('arrow', opts)
  arrowOpen.value = false
}

function closeMenus(): void {
  emojiOpen.value = false
  arrowOpen.value = false
  spotOpen.value = false
  roleOpen.value = false
}

function selectRibbonTab(id: BuilderRibbonTab): void {
  ribbonTab.value = id
  builderRibbonToolOwner.value = 'course'
  closeMenus()
  if (id === 'anim') emit('animPane', true)
}

function onRibbonSelect(id: string): void {
  const tab = BUILDER_RIBBON_TABS.find((item) => item.id === id)
  if (tab) selectRibbonTab(tab.id)
}

function toggleEmoji(): void {
  const next = !emojiOpen.value
  closeMenus()
  emojiOpen.value = next
}

function toggleArrow(): void {
  emit('awake')
  const next = !arrowOpen.value
  closeMenus()
  arrowOpen.value = next
}

function toggleSpotlight(): void {
  emit('awake')
  const next = !spotOpen.value
  closeMenus()
  if (!spotlight.value) {
    emit('spotlight')
    spotOpen.value = true
    return
  }
  spotOpen.value = next
}

function toggleRoles(): void {
  emit('awake')
  const next = !roleOpen.value
  closeMenus()
  roleOpen.value = next
}

function pickRole(role: string): void {
  emit('awake')
  emit('role', role)
  roleOpen.value = false
  setRoleDepth(roleDepth.value)
}

function onMascot(file: { id: string; url: string }): void {
  emit('awake')
  emit('roleAsset', file)
  setRoleDepth(roleDepth.value)
}

function setRoleDepth(depth: TrainingRoleDepth): void {
  roleDepth.value = depth
  for (const overlay of props.step.overlays || []) {
    if (overlay.kind === 'role') overlay.depth = depth
  }
}

function onSpotRadius(event: Event): void {
  const overlay = spotlight.value
  const input = event.target
  if (!overlay || !(input instanceof HTMLInputElement)) return
  overlay.r = clampSpotlightScale(Number(input.value))
}

function clearSpotlight(): void {
  const spot = spotlight.value
  assignTrainingStepField(
    props.step,
    'overlays',
    (props.step.overlays || []).filter((overlay) => overlay !== spot)
  )
  spotOpen.value = false
}
</script>

<template>
  <div
    v-if="inCourseBuilder"
    class="builder-ribbon"
  >
    <TrainingBuilderRibbonBar
      :tabs="BUILDER_RIBBON_TABS"
      :active="ribbonTab"
      :save-label="props.saveLabel"
      :save-tone="props.saveTone"
      :publish-state="props.publishState"
      @select="onRibbonSelect"
      @save="emit('save')"
      @publish="emit('publish')"
      @info="emit('info')"
      @preview="emit('preview')"
    />
    <div
      v-show="showCourseTools"
      id="builder-ribbon-panel"
      class="builder-ribbon__panel"
      role="tabpanel"
      :aria-labelledby="`builder-ribbon-tab-${ribbonTab}`"
    >
      <div
        v-show="ribbonTab === 'slide'"
        class="builder-ribbon__pane"
      >
        <section class="builder-ribbon__group">
          <div class="builder-ribbon__tools">
            <TrainingBuilderPickButton
              :model-value="moduleValue"
              :options="moduleOptions"
              :caption="String(t('training.builder.module'))"
              @change="onPage"
            >
              <template #icon>
                <AppWindow
                  class="builder-ribbon__icon"
                  aria-hidden="true"
                />
              </template>
            </TrainingBuilderPickButton>
            <TrainingBuilderPickButton
              :model-value="step.modal_key || ''"
              :options="modalOptions"
              :caption="String(t('training.builder.modal'))"
              @change="onModal"
            >
              <template #icon>
                <PanelsTopLeft
                  class="builder-ribbon__icon"
                  aria-hidden="true"
                />
              </template>
            </TrainingBuilderPickButton>
            <TrainingBuilderLayoutPicker
              :step="step"
              @applied="emit('awake')"
            />
          </div>
        </section>
        <section
          v-if="showDiagrams"
          class="builder-ribbon__group"
        >
          <div class="builder-ribbon__tools">
            <TrainingBuilderPickButton
              :model-value="diagramValue"
              :options="diagramOptions"
              :caption="String(t('training.builder.diagram'))"
              @change="onDiagram"
            >
              <template #icon>
                <Waypoints
                  class="builder-ribbon__icon"
                  aria-hidden="true"
                />
              </template>
              <template
                v-if="offersFullCanvas"
                #above
              >
                <TrainingBuilderFullCanvasToggle :step="step" />
              </template>
            </TrainingBuilderPickButton>
            <TrainingBuilderLibraryPicker :step="step" />
            <TrainingTopicOptionsPanel
              v-if="offersTopics"
              :step="step"
            />
            <TrainingSlideBackgroundPicker
              v-if="isCanvas || (step.type === 'page' && !step.page_key)"
              :step="step"
              @applied="emit('awake')"
            />
          </div>
        </section>
        <section class="builder-ribbon__group">
          <div class="builder-ribbon__tools">
            <label class="builder-toolbar__pull">
              <Users
                class="builder-ribbon__icon"
                aria-hidden="true"
              />
              <ElCheckbox
                :model-value="Boolean(step.pull_users)"
                @change="onPullUsers"
              />
              <span><I18nText k="training.builder.pullUsers" /></span>
            </label>
          </div>
        </section>
        <section class="builder-ribbon__group">
          <div class="builder-ribbon__tools">
            <label class="builder-toolbar__pull">
              <ShieldCheck
                class="builder-ribbon__icon"
                aria-hidden="true"
              />
              <ElCheckbox
                :model-value="Boolean(step.mandatory)"
                @change="onMandatory"
              />
              <span :title="t('training.builder.mandatoryHint')">
                <I18nText k="training.builder.mandatory" />
              </span>
            </label>
            <label class="builder-toolbar__pull">
              <Repeat
                class="builder-ribbon__icon"
                aria-hidden="true"
              />
              <ElCheckbox
                :model-value="Boolean(step.always_play)"
                @change="onAlwaysPlay"
              />
              <span :title="t('training.builder.alwaysPlayHint')">
                <I18nText k="training.builder.alwaysPlay" />
              </span>
            </label>
          </div>
        </section>
        <section class="builder-ribbon__group">
          <div class="builder-ribbon__tools">
            <TrainingBuilderRibbonCommands :commands="['find', 'export']" />
          </div>
        </section>
      </div>
      <TrainingBuilderEditBar
        v-show="ribbonTab === 'edit'"
        :step="step"
        :selected-id="selectedId"
        @awake="emit('awake')"
      />
      <div
        v-show="ribbonTab === 'marks'"
        class="builder-ribbon__pane"
      >
        <section class="builder-ribbon__group">
          <div class="builder-ribbon__tools">
            <ElButton
              size="small"
              class="admin-swiss-btn"
              @click="addTextBubble"
            >
              <Type
                class="builder-ribbon__icon"
                aria-hidden="true"
              />
              <I18nText k="training.builder.insertTextBox" />
            </ElButton>
            <TrainingInsertObjects
              @shape="onInsertShape"
              @table="onInsertTable"
              @field="onInsertField"
              @comment="onInsertComment"
            />
            <div
              class="builder-toolbar__menu"
              @click.stop
            >
              <ElButton
                size="small"
                class="admin-swiss-btn"
                @click="toggleArrow"
              >
                <ArrowUpRight
                  class="builder-ribbon__icon"
                  aria-hidden="true"
                />
                <I18nText k="training.builder.overlayArrow" />
              </ElButton>
              <div
                v-if="arrowOpen"
                class="builder-toolbar__sheet"
              >
                <TrainingArrowPicker @pick="pickArrow" />
              </div>
            </div>
            <div
              class="builder-toolbar__menu"
              @click.stop
            >
              <ElButton
                size="small"
                class="admin-swiss-btn"
                @click="toggleEmoji"
              >
                <Smile
                  class="builder-ribbon__icon"
                  aria-hidden="true"
                />
                <I18nText k="training.builder.insertSymbol" />
              </ElButton>
              <div
                v-if="emojiOpen"
                class="builder-toolbar__sheet"
              >
                <TrainingEmojiPicker @pick="pickEmoji" />
              </div>
            </div>
            <label class="builder-toolbar__upload">
              <Image
                class="builder-ribbon__icon"
                aria-hidden="true"
              />
              <I18nText k="training.builder.toolImage" />
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                @change="onImage"
              />
            </label>
          </div>
        </section>
        <section class="builder-ribbon__group">
          <div class="builder-ribbon__tools">
            <div
              class="builder-toolbar__menu"
              @click.stop
            >
              <ElButton
                size="small"
                class="admin-swiss-btn"
                :class="{ 'is-on': Boolean(spotlight) }"
                @click="toggleSpotlight"
              >
                <Sun
                  class="builder-ribbon__icon"
                  aria-hidden="true"
                />
                <I18nText k="training.builder.toolSpotlight" />
              </ElButton>
              <div
                v-if="spotOpen && spotlight"
                class="builder-toolbar__sheet builder-toolbar__sheet--spot"
              >
                <AdminSwissSegmented
                  v-model="spotShape"
                  equal
                  :options="spotShapeOptions"
                  :aria-label="t('training.builder.spotlightShape')"
                />
                <label class="builder-toolbar__slider">
                  <span><I18nText k="training.builder.spotlightRadius" /></span>
                  <input
                    type="range"
                    min="0.5"
                    max="2.5"
                    step="0.1"
                    :value="spotlightRadius(spotlight)"
                    @input="onSpotRadius($event)"
                  />
                </label>
                <button
                  type="button"
                  class="builder-toolbar__clear"
                  @click="clearSpotlight"
                >
                  <Eraser
                    class="builder-ribbon__icon"
                    aria-hidden="true"
                  />
                  <I18nText k="training.builder.spotlightClear" />
                </button>
              </div>
            </div>
          </div>
        </section>
        <section class="builder-ribbon__group">
          <div class="builder-ribbon__tools">
            <div
              class="builder-toolbar__menu"
              @click.stop
            >
              <ElButton
                size="small"
                class="admin-swiss-btn"
                :class="{ 'is-on': roleOpen }"
                @click="toggleRoles"
              >
                <Users
                  class="builder-ribbon__icon"
                  aria-hidden="true"
                />
                <I18nText k="training.builder.toolRoles" />
              </ElButton>
              <div
                v-if="roleOpen"
                class="builder-toolbar__sheet builder-toolbar__sheet--roles"
              >
                <TrainingRolePicker @pick="pickRole" />
                <div class="builder-toolbar__depth">
                  <ElButton
                    size="small"
                    class="admin-swiss-btn"
                    :class="{ 'is-on': roleDepth === 'behind' }"
                    @click="setRoleDepth('behind')"
                  >
                    <Layers
                      class="builder-ribbon__icon"
                      aria-hidden="true"
                    />
                    <I18nText k="training.builder.roleBehind" />
                  </ElButton>
                  <ElButton
                    size="small"
                    class="admin-swiss-btn"
                    :class="{ 'is-on': roleDepth === 'front' }"
                    @click="setRoleDepth('front')"
                  >
                    <UserRound
                      class="builder-ribbon__icon"
                      aria-hidden="true"
                    />
                    <I18nText k="training.builder.roleFront" />
                  </ElButton>
                </div>
              </div>
            </div>
            <TrainingBuilderMascotField @placed="onMascot" />
          </div>
        </section>
        <section class="builder-ribbon__group">
          <div class="builder-ribbon__tools">
            <TrainingBuilderRibbonCommands :commands="['paint']" />
          </div>
        </section>
      </div>
      <TrainingTransitionPane
        v-show="ribbonTab === 'transition'"
        :step="step"
        @change="emit('transition', $event)"
        @preview="emit('transitionPreview')"
        @apply-all="emit('transitionAll')"
      />
      <div
        v-show="ribbonTab === 'anim'"
        class="builder-ribbon__pane"
      >
        <section class="builder-ribbon__group">
          <div class="builder-ribbon__tools">
            <ElButton
              size="small"
              class="admin-swiss-btn"
              :class="{ 'is-on': animPane }"
              :aria-pressed="animPane"
              @click="emit('animPane', !animPane)"
            >
              <I18nText
                primary-only
                k="training.builder.animPane"
              />
            </ElButton>
            <TrainingBuilderAnimSync />
          </div>
        </section>
      </div>
      <TrainingBuilderRibbonExtras
        :step="step"
        :tab="ribbonTab"
        :show-vod="showVod"
        @awake="emit('awake')"
        @video="onVodVideo"
        @autoplay="onVodAutoplay"
      />
    </div>
    <div
      v-show="showCanvasTools"
      :id="BUILDER_CANVAS_TOOLS_TARGET"
      class="builder-ribbon__panel builder-ribbon__panel--canvas"
    />
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped src="./trainingBuilderRibbon.css"></style>
