<script setup lang="ts">
/**
 * InternationalLanding - Google-homepage-inspired MindGraph landing page.
 * Centered prompt bar + large diagram cards. Account actions live in the app sidebar.
 */
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { storeToRefs } from 'pinia'

import { ElAvatar, ElButton, ElIcon } from 'element-plus'
import 'element-plus/es/components/avatar/style/css'

import { Loading } from '@element-plus/icons-vue'

import { Check, Globe } from '@lucide/vue'

import mindgraphLogo from '@/assets/mindgraph-logo-md.png'
import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import { useLanguage, useNotifications } from '@/composables'
import { useBrowserPluginInstalled } from '@/composables/browserPluginPresence'
import { VALID_DIAGRAM_TYPES } from '@/composables/canvasPage/diagramTypeMaps'
import { normalizeDiagramTypeKey } from '@/composables/canvasPage/newCanvasBootstrap'
import { executeLandingPrompt } from '@/composables/mindgraph/runLandingPromptGeneration'
import { useLandingGenerateGraph } from '@/composables/mindgraph/useLandingGenerateGraph'
import { galleryAnimSelected, pickGalleryCard } from '@/composables/training/galleryCardPick'
import { useTrainingDeckNav } from '@/composables/training/trainingDeckNav'
import { isTrainingInlineHost } from '@/composables/training/trainingInlineHost'
import { useGalleryCardPress } from '@/composables/training/useGalleryCardPress'
import {
  LANDING_PROMPT_EXAMPLE_KEYS,
  LANDING_PROMPT_MAX_LENGTH,
  type LandingPromptExampleKey,
  advancedDiagramCards,
  eightThinkingMapCards,
  isLandingDiagramComingSoon,
} from '@/config/landingQuickAccess'
import { useAuthStore, useUIStore } from '@/stores'
import { useLiveTranslationStore } from '@/stores/liveTranslation'
import type { SavedDiagram } from '@/stores/savedDiagrams'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import { isTeacherOffline } from '@/teacher/runtime'
import type { DiagramType } from '@/types'
import { LIVE_TRANSLATE_LANGUAGES } from '@/utils/translateLanguages'

import DiagramPreviewSvg from './DiagramPreviewSvg.vue'
import IntlDiagramDropdown from './IntlDiagramDropdown.vue'
import MindGraphCollabPanel from './MindGraphCollabPanel.vue'
import MindGraphLanguageSwitcher from './MindGraphLanguageSwitcher.vue'

const teacherOffline = isTeacherOffline()
const route = useRoute()
const router = useRouter()
const deckNav = useTrainingDeckNav()
const { t } = useLanguage()
const inSlide = isTrainingInlineHost()
const builder = useTrainingBuilderStore()
const {
  holdingType,
  onPointerDown: onCardPointerDown,
  onPointerUp: onCardPointerUp,
  onPointerLeave: onCardPointerLeave,
  swallowClick: swallowCardClick,
} = useGalleryCardPress({
  active: () => Boolean(deckNav && inSlide && builder.current && !builder.previewing),
  openDiagram: (type) => deckNav?.openDiagram(type),
})
const browserPluginInstalled = useBrowserPluginInstalled()
const authStore = useAuthStore()
const uiStore = useUIStore()
const notify = useNotifications()
const {
  loadPhase,
  isGenerating,
  generateLandingGraph,
  beginGeneration,
  releaseRun,
  endGeneration,
  isCurrentRun,
  cancelInFlightGeneration,
} = useLandingGenerateGraph({
  t,
  notify,
})
const liveTranslationStore = useLiveTranslationStore()
const {
  enabled: translationOn,
  connecting: translationConnecting,
  targetLanguage: translationTargetLang,
} = storeToRefs(liveTranslationStore)

function openBrowserPlugin(): void {
  void router.push('/browser-plugin')
}

function handleTranslateCommand(command: string): void {
  if (command === '__toggle__') {
    liveTranslationStore.toggle()
  } else {
    liveTranslationStore.setTargetLanguage(command)
  }
}

const TYPE_TO_ZH_NAME: Record<DiagramType, string> = {
  circle_map: '圆圈图',
  bubble_map: '气泡图',
  double_bubble_map: '双气泡图',
  tree_map: '树形图',
  brace_map: '括号图',
  flow_map: '流程图',
  multi_flow_map: '复流程图',
  bridge_map: '桥形图',
  mindmap: '思维导图',
  mind_map: '思维导图',
  concept_map: '概念图',
  diagram: '图表',
}

// ── Prompt generation ──

const promptText = ref('')

const landingExampleKeys = LANDING_PROMPT_EXAMPLE_KEYS

const activeExampleIndex = ref(0)
const EXAMPLE_ROTATE_MS = 5000
let exampleRotateTimer: ReturnType<typeof setInterval> | null = null

function applyLandingExample(key: LandingPromptExampleKey): void {
  promptText.value = t(key)
}

function applyActiveLandingExample(): void {
  applyLandingExample(landingExampleKeys[activeExampleIndex.value])
}

function startExampleRotation(): void {
  if (exampleRotateTimer) return
  exampleRotateTimer = setInterval(() => {
    activeExampleIndex.value = (activeExampleIndex.value + 1) % landingExampleKeys.length
  }, EXAMPLE_ROTATE_MS)
}

function stopExampleRotation(): void {
  if (!exampleRotateTimer) return
  clearInterval(exampleRotateTimer)
  exampleRotateTimer = null
}

async function handlePromptSubmit() {
  if (deckNav && builder.previewing) return
  await executeLandingPrompt({
    text: promptText.value,
    t,
    notify,
    router,
    isAuthenticated: authStore.isAuthenticated,
    onAuthRequired: () => {
      authStore.handleTokenExpired(undefined, undefined)
    },
    canApply: () => authStore.isAuthenticated,
    generation: {
      isGenerating,
      generateLandingGraph,
      beginGeneration,
      endGeneration,
      releaseRun,
      isCurrentRun,
    },
    onOpenCanvas: (diagramType) => {
      if (!deckNav) return false
      deckNav.openDiagram(diagramType)
      return true
    },
    onStart: stopExampleRotation,
    onFinish: startExampleRotation,
  })
}

function handlePromptKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    handlePromptSubmit()
  }
}

// ── Diagram dropdown ──

const showDropdown = ref(false)
const promptSectionRef = ref<HTMLElement | null>(null)

function handlePromptFocus() {
  if (!authStore.isAuthenticated) {
    authStore.handleTokenExpired(undefined, undefined)
    return
  }
  showDropdown.value = true
}

function handleClickOutside(event: MouseEvent) {
  if (!promptSectionRef.value) return
  if (!promptSectionRef.value.contains(event.target as Node)) {
    showDropdown.value = false
  }
}

function savedDiagramCanvasType(diagram: SavedDiagram): DiagramType | null {
  const type = normalizeDiagramTypeKey(diagram.diagram_type)
  if (!type || !VALID_DIAGRAM_TYPES.includes(type as DiagramType)) return null
  return type as DiagramType
}

function handleDiagramSelect(diagram: SavedDiagram) {
  showDropdown.value = false
  cancelInFlightGeneration()
  const canvasType = savedDiagramCanvasType(diagram)
  if (deckNav) {
    if (!builder.previewing && canvasType) deckNav.openDiagram(canvasType)
    return
  }
  nextTick(() => {
    router.push({
      path: '/canvas',
      query: { diagramId: diagram.id.toString() },
    })
  })
}

onUnmounted(() => {
  document.removeEventListener('mousedown', handleClickOutside)
  stopExampleRotation()
})

// ── Card click ──

function onCardClick(item: { type: DiagramType }, event: MouseEvent): void {
  if (isLandingDiagramComingSoon(item.type)) {
    event.preventDefault()
    event.stopPropagation()
    return
  }
  if (swallowCardClick(event)) return
  handleCardClick(item, event)
}

function handleCardClick(item: { type: DiagramType }, event?: MouseEvent) {
  if (deckNav && inSlide && builder.current) {
    if (!builder.previewing) pickGalleryCard(item.type)
    return
  }
  const raw = event?.target
  if (deckNav) return
  if (raw instanceof Element && raw.closest('.builder-stage')) return
  cancelInFlightGeneration()
  const zhName = TYPE_TO_ZH_NAME[item.type]
  if (zhName) uiStore.setSelectedChartType(zhName)
  router.push({ path: '/canvas', query: { type: item.type } })
}

/** Inline collab panel; same QR behaviour as MindGraph container landing. */
const collabPanelRef = ref<InstanceType<typeof MindGraphCollabPanel> | null>(null)

onMounted(() => {
  if (!teacherOffline) {
    document.addEventListener('mousedown', handleClickOutside)
    startExampleRotation()
  }
  const joinWorkshopCode = route.query.join_workshop as string | undefined
  if (!joinWorkshopCode) {
    return
  }
  const newQuery = { ...route.query }
  delete newQuery.join_workshop
  router.replace({ query: newQuery })
  collabPanelRef.value?.prefillAndAutoJoin(joinWorkshopCode)
})
</script>

<template>
  <div class="intl-landing">
    <div class="intl-landing-chrome">
      <button
        v-if="!teacherOffline && !browserPluginInstalled"
        type="button"
        class="intl-plugin-entry"
        @click="openBrowserPlugin"
      >
        <span class="intl-plugin-entry__badge">
          <I18nText
            k="mindmate.pluginDownloadBadge"
            dense
            primary-only
          />
        </span>
        <span class="intl-plugin-entry__label">
          <I18nText
            k="mindmate.pluginDownload"
            dense
            primary-only
          />
        </span>
      </button>
      <MindGraphCollabPanel
        v-if="!teacherOffline"
        ref="collabPanelRef"
      />
      <MindGraphLanguageSwitcher variant="floating" />
      <ElDropdown
        v-if="authStore.isAdmin"
        trigger="click"
        placement="bottom-end"
        popper-class="mindgraph-translate-popper"
        class="intl-translate-btn"
        @command="handleTranslateCommand"
      >
        <ElButton
          size="small"
          circle
          :loading="translationConnecting"
          :type="translationOn ? 'primary' : 'default'"
          :aria-pressed="translationOn"
          :aria-label="t('canvas.translation.aria')"
          class="intl-translate-btn__trigger"
        >
          <Globe class="w-4.25 h-4.25" />
        </ElButton>
        <template #dropdown>
          <ElDropdownMenu>
            <ElDropdownItem command="__toggle__">
              <span class="translate-lang-row">
                <span class="translate-lang-label">
                  <I18nText
                    v-if="translationOn"
                    k="canvas.translation.stop"
                  /><I18nText
                    v-else
                    k="canvas.translation.start"
                  />
                </span>
              </span>
            </ElDropdownItem>
            <ElDivider style="margin: 4px 0" />
            <ElDropdownItem
              v-for="lang in LIVE_TRANSLATE_LANGUAGES"
              :key="lang.code"
              :command="lang.code"
            >
              <span class="translate-lang-row">
                <span
                  class="translate-lang-label"
                  dir="auto"
                  >{{ lang.label }}</span
                >
                <Check
                  v-if="translationTargetLang === lang.code"
                  class="translate-lang-check w-4 h-4 shrink-0 opacity-70"
                  aria-hidden="true"
                />
              </span>
            </ElDropdownItem>
          </ElDropdownMenu>
        </template>
      </ElDropdown>
    </div>
    <!-- Scrollable content -->
    <div class="intl-scroll">
      <!-- Hero: logo left, title + slogan right -->
      <div class="intl-hero">
        <div class="intl-logo-wrapper">
          <div class="intl-logo-inner">
            <ElAvatar
              :src="mindgraphLogo"
              alt="MindGraph"
              :size="96"
              shape="square"
              class="intl-logo"
            />
          </div>
        </div>
        <div class="intl-hero-text">
          <h1 class="intl-title">MindGraph</h1>
          <p class="intl-subtitle"><I18nText k="landing.international.subtitle" /></p>
        </div>
      </div>

      <!-- Pill-shaped prompt bar + dropdown -->
      <div
        v-if="!teacherOffline"
        ref="promptSectionRef"
        class="intl-prompt-section"
      >
        <LlmPhaseRing
          :phase="loadPhase"
          :active="isGenerating"
          border-radius="999px"
          streaming-variant="qwen"
          ring-padding="3px"
          class="intl-prompt-ring"
        >
          <div
            class="intl-prompt-wrapper"
            :class="{ 'intl-prompt-generating': isGenerating }"
          >
            <input
              v-model="promptText"
              type="text"
              class="intl-prompt-input"
              :placeholder="t('landing.international.promptPlaceholder')"
              :disabled="isGenerating"
              :maxlength="LANDING_PROMPT_MAX_LENGTH"
              @keydown="handlePromptKeydown"
              @focus="handlePromptFocus"
            />
            <button
              class="intl-prompt-send"
              :disabled="!promptText.trim() || isGenerating || !authStore.isAuthenticated"
              @click="handlePromptSubmit"
            >
              <ElIcon
                v-if="isGenerating"
                class="is-loading"
              >
                <Loading />
              </ElIcon>
              <svg
                v-else
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <line
                  x1="22"
                  y1="2"
                  x2="11"
                  y2="13"
                />
                <polygon points="22 2 15 22 11 13 2 9 22 2" />
              </svg>
            </button>
          </div>
        </LlmPhaseRing>

        <div class="intl-prompt-suggestions">
          <div class="intl-prompt-suggestions-rotator">
            <transition
              name="intl-suggestion-rotate"
              mode="out-in"
            >
              <button
                :key="landingExampleKeys[activeExampleIndex]"
                type="button"
                class="intl-prompt-suggestion"
                :disabled="isGenerating"
                @click="applyActiveLandingExample"
              >
                <I18nText :k="landingExampleKeys[activeExampleIndex]" />
              </button>
            </transition>
          </div>
        </div>

        <!-- Saved-diagram dropdown -->
        <transition name="intl-dd-fade">
          <IntlDiagramDropdown
            v-if="showDropdown && authStore.isAuthenticated"
            class="intl-prompt-dropdown"
            @select="handleDiagramSelect"
          />
        </transition>
      </div>

      <!-- Diagram cards: thinking maps, then advanced diagrams below -->
      <div class="intl-gallery">
        <h2 class="intl-section-title">
          <I18nText k="landing.international.sectionTitle" />
        </h2>
        <div class="intl-grid">
          <div
            v-for="item in eightThinkingMapCards"
            :key="item.type"
            class="intl-card"
            :class="{
              'is-anim-picked': galleryAnimSelected === item.type,
              'is-holding': holdingType === item.type,
            }"
            :data-training-target="`diagram-${item.type}`"
            @pointerdown="onCardPointerDown(item.type, $event)"
            @pointerup="onCardPointerUp"
            @pointercancel="onCardPointerUp"
            @pointerleave="onCardPointerLeave"
            @click="onCardClick(item, $event)"
          >
            <div class="intl-card-preview">
              <DiagramPreviewSvg :type="item.type" />
            </div>
            <h3 class="intl-card-title">
              <I18nText
                :k="item.titleKey"
                layout="beside"
              />
            </h3>
            <p class="intl-card-desc">
              <I18nText
                :k="item.descKey"
                layout="beside"
              />
            </p>
          </div>
        </div>
        <h2 class="intl-section-title intl-section-title--secondary">
          <I18nText k="landing.international.advancedDiagramsTitle" />
        </h2>
        <div class="intl-grid">
          <template
            v-for="item in advancedDiagramCards"
            :key="item.type"
          >
            <I18nTooltip
              v-if="isLandingDiagramComingSoon(item.type)"
              k="landing.diagramGrid.comingSoon"
              :trigger="['hover', 'click']"
            >
              <div
                class="intl-card is-coming-soon"
                aria-disabled="true"
                :data-training-target="`diagram-${item.type}`"
                @click="onCardClick(item, $event)"
              >
                <div class="intl-card-preview">
                  <DiagramPreviewSvg :type="item.type" />
                </div>
                <h3 class="intl-card-title">
                  <I18nText
                    :k="item.titleKey"
                    layout="beside"
                  />
                </h3>
                <p class="intl-card-desc">
                  <I18nText
                    :k="item.descKey"
                    layout="beside"
                  />
                </p>
              </div>
            </I18nTooltip>
            <div
              v-else
              class="intl-card"
              :class="{
                'is-anim-picked': galleryAnimSelected === item.type,
                'is-holding': holdingType === item.type,
              }"
              :data-training-target="`diagram-${item.type}`"
              @pointerdown="onCardPointerDown(item.type, $event)"
              @pointerup="onCardPointerUp"
              @pointercancel="onCardPointerUp"
              @pointerleave="onCardPointerLeave"
              @click="onCardClick(item, $event)"
            >
              <div class="intl-card-preview">
                <DiagramPreviewSvg :type="item.type" />
              </div>
              <h3 class="intl-card-title">
                <I18nText
                  :k="item.titleKey"
                  layout="beside"
                />
              </h3>
              <p class="intl-card-desc">
                <I18nText
                  :k="item.descKey"
                  layout="beside"
                />
              </p>
            </div>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.intl-landing-chrome {
  position: absolute;
  top: 16px;
  right: 16px;
  z-index: 21;
  display: flex;
  align-items: center;
  gap: 8px;
}

.intl-landing-chrome :deep(.mindgraph-lang-switcher-root--floating) {
  position: static;
  top: auto;
  right: auto;
}

.intl-plugin-entry {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 24px;
  padding: 0 10px 0 3px;
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  background: #fff;
  color: #44403c;
  font-size: 12px;
  font-weight: 500;
  line-height: 1;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
}

.intl-plugin-entry:hover {
  background: #f5f5f4;
  border-color: #d6d3d1;
}

.intl-plugin-entry:focus-visible {
  outline: 2px solid rgba(68, 64, 60, 0.35);
  outline-offset: 2px;
}

.intl-plugin-entry__badge {
  display: inline-flex;
  align-items: center;
  height: 18px;
  padding: 0 6px;
  border-radius: 999px;
  background: #f5f3ff;
  color: #7c3aed;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.04em;
}

.intl-plugin-entry__label {
  white-space: nowrap;
}

.intl-landing-chrome :deep(.join-workshop-btn) {
  --el-button-bg-color: #ffffff;
  --el-button-border-color: #e7e5e4;
  --el-button-hover-bg-color: #f5f5f4;
  --el-button-hover-border-color: #d6d3d1;
  --el-button-text-color: #44403c;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
}

/* Translate button — white floating style when inactive */
.intl-translate-btn__trigger.el-button--default {
  --el-button-bg-color: #ffffff;
  --el-button-border-color: #e7e5e4;
  --el-button-hover-bg-color: #f5f5f4;
  --el-button-hover-border-color: #d6d3d1;
  --el-button-text-color: #44403c;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
}

/* Centered label with checkmark in the gutter */
.translate-lang-row {
  position: relative;
  display: block;
  box-sizing: border-box;
  width: 100%;
  padding: 5px 20px;
  min-height: 1.35em;
}

.translate-lang-label {
  display: block;
  width: 100%;
  text-align: center;
}

.translate-lang-check {
  position: absolute;
  top: 50%;
  right: 4px;
  transform: translateY(-50%);
}

.intl-landing {
  position: relative;
  isolation: isolate;
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  /* Cool neutral canvas — aligns with card preview (#f8f9fa) + Swiss clarity */
  background-color: rgb(248 250 252);
  color-scheme: light;
  /* Flow animation lives on the full viewport layer (not on .intl-scroll — see below) */
  background-image: linear-gradient(
    97deg,
    transparent 0%,
    transparent 32%,
    rgba(148, 163, 184, 0.32) 38%,
    rgba(255, 255, 255, 0.98) 46%,
    rgba(102, 126, 234, 0.26) 49.5%,
    rgba(237, 233, 254, 0.75) 50%,
    rgba(118, 75, 162, 0.12) 50.8%,
    rgba(248, 250, 252, 0.95) 53%,
    rgba(100, 116, 139, 0.28) 61%,
    transparent 72%,
    transparent 100%
  );
  background-size: 300% 100%;
  background-position: 0% 50%;
  background-repeat: no-repeat;
  /* Linear + negative delay: avoid slow ease at loop join and first paint */
  animation: intlScrollSheen 19s linear infinite;
  animation-delay: -6s;
}

.intl-landing::before,
.intl-landing::after {
  content: '';
  position: absolute;
  pointer-events: none;
  z-index: 0;
}

.intl-landing::before {
  top: -32%;
  left: -52%;
  width: 205%;
  height: 195%;
  background: linear-gradient(
    104deg,
    transparent 0%,
    transparent 26%,
    rgba(148, 163, 184, 0.14) 38%,
    rgba(102, 126, 234, 0.12) 50%,
    rgba(226, 232, 240, 0.78) 51%,
    rgba(118, 75, 162, 0.1) 52%,
    rgba(148, 163, 184, 0.16) 62%,
    transparent 100%
  );
  filter: blur(11px);
  transform: translateX(-6%) rotate(1.25deg);
  animation: intlScrollWindPrimary 28s linear infinite;
  animation-delay: -10s;
}

.intl-landing::after {
  top: -20%;
  right: -72%;
  width: 190%;
  height: 180%;
  background: linear-gradient(
    -68deg,
    transparent 0%,
    rgba(241, 245, 249, 0.95) 40%,
    rgba(255, 255, 255, 0.75) 49%,
    rgba(102, 126, 234, 0.1) 51%,
    rgba(100, 116, 139, 0.16) 58%,
    transparent 100%
  );
  filter: blur(9px);
  opacity: 1;
  animation: intlScrollWindSecondary 36s linear infinite;
  animation-delay: -18s;
}

.intl-scroll {
  position: relative;
  z-index: 1;
  flex: 1 1 0;
  width: 100%;
  min-height: 0;
  box-sizing: border-box;
  overflow-x: hidden;
  overflow-y: auto;
  /* Extra bottom inset so the last cards clear the overlaid ICP line */
  padding: 0 20px 56px;
}

@keyframes intlScrollSheen {
  0%,
  100% {
    background-position: 0% 50%;
  }
  50% {
    background-position: 100% 50%;
  }
}

@keyframes intlScrollWindPrimary {
  0%,
  100% {
    transform: translateX(-6%) translateY(0) rotate(1.25deg);
  }
  50% {
    transform: translateX(38%) translateY(4%) rotate(0.9deg);
  }
}

@keyframes intlScrollWindSecondary {
  0%,
  100% {
    transform: translateX(8%) translateY(-5%);
  }
  50% {
    transform: translateX(-32%) translateY(7%);
  }
}

@media (prefers-reduced-motion: reduce) {
  .intl-landing {
    animation: none;
    background-position: 50% 50%;
  }

  .intl-landing::before,
  .intl-landing::after {
    animation: none;
  }
}

/* ── Hero ── */

.intl-hero {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: center;
  gap: 24px;
  padding-top: clamp(16px, 2.4vh, 48px);
  margin-bottom: clamp(8px, 1.6vh, 24px);
}

.intl-hero-text {
  display: flex;
  flex-direction: column;
}

@property --rainbow-angle {
  syntax: '<angle>';
  inherits: false;
  initial-value: 0deg;
}

.intl-logo-wrapper {
  position: relative;
  width: 104px;
  height: 104px;
  border-radius: 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.intl-logo-wrapper::before {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: 20px;
  padding: 4px;
  --rainbow-angle: 0deg;
  background: conic-gradient(
    from var(--rainbow-angle) at 50% 50%,
    #e7e5e4 0deg,
    #d6d3d1 45deg,
    #a8a29e 90deg,
    #667eea 135deg,
    #764ba2 180deg,
    #667eea 225deg,
    #78716c 270deg,
    #d6d3d1 315deg,
    #e7e5e4 360deg
  );
  mask:
    linear-gradient(#fff 0 0) content-box,
    linear-gradient(#fff 0 0);
  -webkit-mask:
    linear-gradient(#fff 0 0) content-box,
    linear-gradient(#fff 0 0);
  mask-composite: exclude;
  -webkit-mask-composite: xor;
  animation: intl-rainbow 2.5s linear infinite;
}

@keyframes intl-rainbow {
  to {
    --rainbow-angle: 360deg;
  }
}

.intl-logo-inner {
  position: relative;
  width: 96px;
  height: 96px;
  border-radius: 16px;
  overflow: hidden;
  background: var(--el-bg-color, #fff);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
}

.intl-logo {
  border-radius: 16px;
}

.intl-logo :deep(img) {
  object-fit: cover;
}

.intl-title {
  font-size: 48px;
  font-weight: 700;
  color: var(--el-text-color-primary, #1c1917);
  margin: 0 0 4px;
  letter-spacing: -0.02em;
  line-height: 1.1;
}

.intl-subtitle {
  font-size: 16px;
  color: var(--el-text-color-secondary, #78716c);
  margin: 0;
}

/* ── Prompt bar ── */

.intl-prompt-section {
  max-width: 680px;
  margin: 0 auto;
  padding: 0 20px;
  position: relative;
}

.intl-prompt-dropdown {
  position: absolute;
  top: calc(100% + 8px);
  left: 20px;
  right: 20px;
  z-index: 50;
}

/* Dropdown fade transition */
.intl-dd-fade-enter-active {
  transition: all 0.2s ease-out;
}

.intl-dd-fade-leave-active {
  transition: all 0.15s ease-in;
}

.intl-dd-fade-enter-from {
  opacity: 0;
  transform: translateY(-6px);
}

.intl-dd-fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

.intl-prompt-ring {
  width: 100%;
  display: block;
}

.intl-prompt-ring :deep(.llm-phase-ring) {
  width: 100%;
  display: block;
}

.intl-prompt-wrapper {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  background: var(--el-bg-color, #fff);
  border-radius: 999px;
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.12);
  transition: all 0.3s ease;
  padding: 6px 6px 6px 0;
}

.intl-prompt-wrapper:focus-within {
  box-shadow: 0 12px 40px rgba(102, 126, 234, 0.25);
  transform: translateY(-2px);
}

.intl-prompt-generating {
  box-shadow:
    0 0 0 3px rgba(102, 126, 234, 0.4),
    0 8px 30px rgba(0, 0, 0, 0.12);
}

.intl-prompt-input {
  flex: 1;
  border: none;
  outline: none;
  padding: 0 20px;
  height: 44px;
  font-size: 16px;
  line-height: 44px;
  font-family: inherit;
  background: transparent;
  color: var(--el-text-color-primary, #333);
  min-width: 0;
}

.intl-prompt-input::placeholder {
  color: var(--el-text-color-placeholder, #999);
}

.intl-prompt-send {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  border: none;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  margin-right: 4px;
  color: #fff;
  flex-shrink: 0;
  transition: opacity 0.2s;
}

.intl-prompt-send:hover:not(:disabled) {
  opacity: 0.85;
}
.intl-prompt-send:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.intl-prompt-suggestions {
  display: flex;
  justify-content: center;
  margin-top: 12px;
  padding: 0 4px;
  height: 32px;
  overflow: hidden;
}

.intl-prompt-suggestions-rotator {
  position: relative;
  max-width: 100%;
  height: 32px;
  overflow: hidden;
  display: flex;
  justify-content: center;
  align-items: center;
}

.intl-prompt-suggestion {
  display: inline-block;
  max-width: 100%;
  border: 1px solid var(--el-border-color-lighter, #e7e5e4);
  background: var(--el-bg-color, #fff);
  color: var(--el-text-color-regular, #57534e);
  border-radius: 999px;
  padding: 6px 12px;
  font-size: 13px;
  line-height: 1.4;
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  transition:
    background 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.intl-prompt-suggestion:hover {
  background: var(--el-fill-color-light, #f5f5f4);
  border-color: var(--el-color-primary-light-5, #c4b5fd);
  color: var(--el-text-color-regular, #57534e);
}

.intl-prompt-suggestion:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.intl-suggestion-rotate-enter-active,
.intl-suggestion-rotate-leave-active {
  transition:
    opacity 0.4s ease,
    transform 0.4s ease;
}

.intl-suggestion-rotate-leave-active {
  position: absolute;
}

.intl-suggestion-rotate-enter-from {
  opacity: 0;
  transform: translateX(48px);
}

.intl-suggestion-rotate-leave-to {
  opacity: 0;
  transform: translateX(-48px);
}

/* ── Gallery (background + wind live on .intl-scroll + .intl-landing) ── */

.intl-gallery {
  --gallery-max: clamp(1400px, 72vw, 2400px);
  --card-pad-y: clamp(8px, 1.4vh, 36px);
  --card-pad-x: clamp(12px, 1.1vw, 36px);
  --card-gap: clamp(8px, 1.4vh, 32px);
  --card-preview-h: clamp(80px, 9.5vh, 220px);
  --card-preview-mb: clamp(6px, 1.4vh, 28px);
  --card-title-size: clamp(16px, 1.05vw, 26px);
  --card-title-mb: clamp(2px, 0.6vh, 10px);
  --card-desc-size: clamp(13px, 0.75vw, 18px);
  width: 100%;
  margin-top: 0;
  padding: clamp(8px, 1.5vh, 28px) 10px clamp(8px, 1.2vh, 24px);
  box-sizing: border-box;
}

.intl-gallery .intl-section-title {
  max-width: var(--gallery-max);
  margin-left: auto;
  margin-right: auto;
  margin-bottom: clamp(6px, 1.2vh, 28px);
  padding-left: 10px;
  padding-right: 10px;
}

.intl-gallery .intl-section-title--secondary {
  margin-top: clamp(8px, 1.8vh, 48px);
}

.intl-gallery .intl-grid {
  max-width: var(--gallery-max);
  margin-left: auto;
  margin-right: auto;
}

.intl-section-title {
  font-size: clamp(20px, 1.25vw, 32px);
  font-weight: 600;
  color: var(--el-text-color-primary, #333);
  margin: 0 0 24px 10px;
}

.intl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: var(--card-gap);
  padding: 0 10px;
}

@media (min-width: 1280px) {
  .intl-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

.intl-grid :deep(.el-tooltip__trigger) {
  min-width: 0;
  display: flex;
}

.intl-grid :deep(.el-tooltip__trigger) .intl-card {
  width: 100%;
  height: 100%;
}

.intl-card {
  background: var(--el-bg-color, #fff);
  border-radius: 12px;
  padding: var(--card-pad-y) var(--card-pad-x);
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.1);
  transition: all 0.3s ease;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 0;
  user-select: none;
  border: 2px solid transparent;
}

.intl-card:hover {
  transform: translateY(-4px);
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.2);
  border-color: #667eea;
}

.intl-card:active {
  transform: translateY(-2px);
}

.intl-card.is-coming-soon,
.intl-card.is-coming-soon:hover,
.intl-card.is-coming-soon:active {
  cursor: not-allowed;
  opacity: 0.48;
  filter: grayscale(0.85);
  transform: none;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.1);
  border-color: transparent;
}

.intl-card.is-coming-soon:hover :deep(.diagram-svg .anim-node) {
  animation: none;
}

.intl-card.is-anim-picked,
.intl-card.is-anim-picked:hover,
.intl-card.is-holding,
.intl-card.is-holding:hover {
  border-color: #1c1917;
}

.intl-card-preview {
  width: 100%;
  height: var(--card-preview-h);
  margin-bottom: var(--card-preview-mb);
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--el-fill-color-lighter, #f8f9fa);
  border-radius: 8px;
  overflow: hidden;
}

.intl-card-preview :deep(.diagram-preview) {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
}

.intl-card-preview :deep(svg) {
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.intl-card-title {
  font-size: var(--card-title-size);
  font-weight: 600;
  color: var(--el-text-color-primary, #333);
  margin: 0 0 var(--card-title-mb);
  text-align: center;
  width: 100%;
  min-width: 0;
}

.intl-card-title :deep(.i18n-label),
.intl-card-desc :deep(.i18n-label) {
  width: 100%;
}

.intl-card-title :deep(.i18n-label:not(.i18n-label--beside)),
.intl-card-desc :deep(.i18n-label:not(.i18n-label--beside)) {
  align-items: center;
}

.intl-card-title :deep(.i18n-label:not(.i18n-label--beside) .i18n-label__primary),
.intl-card-title :deep(.i18n-label:not(.i18n-label--beside) .i18n-label__secondary),
.intl-card-desc :deep(.i18n-label:not(.i18n-label--beside) .i18n-label__primary),
.intl-card-desc :deep(.i18n-label:not(.i18n-label--beside) .i18n-label__secondary) {
  text-align: center;
}

.intl-card-desc {
  font-size: var(--card-desc-size);
  color: var(--el-text-color-secondary, #666);
  text-align: center;
  margin: 0;
  width: 100%;
  min-width: 0;
}

/* Hover animation on SVG previews — staggered pulse matching old gallery */
.intl-card:hover :deep(.diagram-svg .anim-node) {
  transform-origin: center;
  animation: intlNodePulse 2s ease-in-out infinite;
}

.intl-card:hover :deep(.anim-node:nth-child(1 of .anim-node)) {
  animation-delay: 0s;
}
.intl-card:hover :deep(.anim-node:nth-child(2 of .anim-node)) {
  animation-delay: 0.2s;
}
.intl-card:hover :deep(.anim-node:nth-child(3 of .anim-node)) {
  animation-delay: 0.3s;
}
.intl-card:hover :deep(.anim-node:nth-child(4 of .anim-node)) {
  animation-delay: 0.4s;
}
.intl-card:hover :deep(.anim-node:nth-child(5 of .anim-node)) {
  animation-delay: 0.5s;
}
.intl-card:hover :deep(.anim-node:nth-child(6 of .anim-node)) {
  animation-delay: 0.6s;
}
.intl-card:hover :deep(.anim-node:nth-child(7 of .anim-node)) {
  animation-delay: 0.7s;
}
.intl-card:hover :deep(.anim-node:nth-child(8 of .anim-node)) {
  animation-delay: 0.8s;
}

@keyframes intlNodePulse {
  0%,
  20%,
  100% {
    transform: scale(1);
  }
  10% {
    transform: scale(1.3);
  }
}

/* ── Mobile ── */

@media (max-width: 768px) {
  .intl-hero {
    padding-top: 64px;
    gap: 16px;
  }
  .intl-title {
    font-size: 28px;
  }
  .intl-subtitle {
    font-size: 13px;
  }
  .intl-logo-wrapper {
    width: 72px;
    height: 72px;
  }
  .intl-logo-inner {
    width: 64px;
    height: 64px;
  }
  .intl-grid {
    grid-template-columns: repeat(2, 1fr);
    gap: 16px;
    padding: 0 8px;
  }
  .intl-card {
    padding: 16px 12px;
  }
  .intl-card-preview {
    height: 100px;
    margin-bottom: 12px;
  }
  .intl-card-title {
    font-size: 16px;
    margin-bottom: 4px;
  }
  .intl-card-desc {
    font-size: 12px;
  }
  .intl-section-title {
    font-size: 20px;
  }
}

/* ── Dark mode ── */

.dark .intl-prompt-wrapper {
  background: var(--el-bg-color, #1c1917);
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.35);
}

.dark .intl-card {
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
}

.dark .intl-card:hover {
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.45);
}

.dark .intl-card.is-coming-soon,
.dark .intl-card.is-coming-soon:hover,
.dark .intl-card.is-coming-soon:active {
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
}
</style>

<!-- mindgraph-translate-popper global styles live in MindGraphContainer.vue -->
