<script setup lang="ts">
/**
 * MobileLayout — Minimal mobile shell.
 * Top header with back/home button + page title.
 * Content slot fills remaining space; each page owns its own bottom bar.
 */
import { computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ArrowLeft, Home } from '@lucide/vue'

import { useLanguage } from '@/composables'
import { preloadMarkdownRendererForRoute } from '@/composables/core/useMarkdown'
import {
  requestMobileCanvasHeaderSave,
  useMobileCanvasSaveStatus,
} from '@/composables/mobile/mobileCanvasHeaderSaveStatus'
import { navigateBackFromCanvas } from '@/utils/canvasBackNavigation'

const route = useRoute()
const router = useRouter()
const { t } = useLanguage()

watch(
  () => route.path,
  (path) => {
    preloadMarkdownRendererForRoute(path)
  },
  { immediate: true }
)

const isHome = computed(() => route.name === 'MobileHome' || route.path === '/m')

const hideHeader = computed(
  () =>
    isHome.value ||
    route.name === 'MobileMindMate' ||
    route.name === 'MobileMindGraph' ||
    route.name === 'MobileKitty' ||
    route.name === 'MobileOrgs' ||
    route.name === 'MobileVoiceNotes'
)

const showBackButton = computed(() => route.name === 'MobileCanvas')
const canvasSaveStatus = useMobileCanvasSaveStatus()

const canvasSaveStatusToneClass = computed(() => {
  const tone = canvasSaveStatus.value?.tone
  if (tone === 'saving') return 'text-blue-500'
  if (tone === 'dirty') return 'text-amber-600'
  return 'text-gray-400'
})

function goBack(event: MouseEvent) {
  if (event.button !== 0) return
  navigateBackFromCanvas(router, route.path)
}

const pageTitle = computed(() => {
  const name = route.name as string | undefined
  if (!name) return 'MindSpring'
  const map: Record<string, string> = {
    MobileHome: 'MindSpring',
    MobileMindMate: 'MindMate',
    MobileMindGraph: 'MindGraph',
    MobileKitty: 'Kitty',
    MobileOrgs: t('mobile.orgsTitle'),
    MobileVoiceNotes: t('auth.voiceNotes.modalTitle'),
    MobileTraining: t('training.title'),
    MobileTeachingWorkspace: t('canvas.web.workspace'),
    MobileLearningSpace: t('sidebar.learningSpace'),
    MobileCanvas: 'MindGraph',
    MobileAccount: t('sidebar.account', 'Account'),
  }
  return map[name] ?? 'MindSpring'
})

function goHome() {
  router.push('/m')
}
</script>

<template>
  <div class="mobile-layout mg-visual-viewport-shell flex flex-col bg-gray-50">
    <!-- Top header (hidden on landing page and MindMate — those pages own their headers) -->
    <header
      v-if="!hideHeader"
      class="mobile-header grid h-12 grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center px-3 bg-white border-b border-gray-200 shrink-0"
    >
      <div class="flex items-center gap-1 justify-self-start">
        <button
          v-if="showBackButton"
          class="flex items-center justify-center w-8 h-8 rounded-lg active:bg-gray-100 transition-colors"
          :aria-label="t('mobile.navBack', 'Back')"
          @click="goBack"
        >
          <ArrowLeft
            :size="18"
            class="text-gray-500 mg-icon-flip-rtl"
          />
        </button>

        <button
          class="flex items-center justify-center w-8 h-8 rounded-lg active:bg-gray-100 transition-colors"
          :aria-label="t('mobile.navHome', 'Home')"
          @click="goHome"
        >
          <Home
            :size="18"
            class="text-gray-500"
          />
        </button>
      </div>

      <h1 class="px-2 text-center text-base font-semibold text-gray-800 whitespace-nowrap">
        {{ pageTitle }}
      </h1>

      <div class="flex min-w-0 justify-end">
        <button
          v-if="showBackButton && canvasSaveStatus"
          type="button"
          class="min-w-0 truncate border-0 bg-transparent p-0 text-right text-[11px] font-medium leading-tight"
          :class="canvasSaveStatusToneClass"
          :title="t('canvas.topBar.autoSaveTitleSaveVersion')"
          @click="requestMobileCanvasHeaderSave"
        >
          {{ canvasSaveStatus.text }}
        </button>
      </div>
    </header>

    <!-- Page content -->
    <main class="flex-1 min-h-0 flex flex-col overflow-hidden">
      <slot />
    </main>
  </div>
</template>

<style scoped>
.mobile-header {
  -webkit-user-select: none;
  user-select: none;
  z-index: 10;
  padding-top: env(safe-area-inset-top);
}

.mobile-layout {
  padding-left: env(safe-area-inset-left);
  padding-right: env(safe-area-inset-right);
}
</style>
