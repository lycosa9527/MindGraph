<script setup lang="ts">
/**
 * MainLayout - Layout with sidebar and main content area
 * Used for MindMate/MindGraph main page
 */
import { computed, watch } from 'vue'
import { useRoute } from 'vue-router'

import { Lock, PanelLeftOpen } from '@lucide/vue'

import { AppSidebar } from '@/components/sidebar'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useLanguage } from '@/composables/core/useLanguage'
import { preloadMarkdownRendererForRoute } from '@/composables/core/useMarkdown'
import { useTrainingBuilderSidebar } from '@/composables/training/useTrainingBuilderSidebar'
import { useAuthStore } from '@/stores/auth'
import { useUIStore } from '@/stores/ui'
import { isTeacherOffline } from '@/teacher/runtime'
import { certExamLock } from '@/utils/certificationLock'
import { isAdminPublicDashboardRoute } from '@/utils/publicDashboardRoute'
import { isTrainingBuilderPath } from '@/utils/trainingClient'

const route = useRoute()

watch(
  () => route.path,
  (path) => {
    preloadMarkdownRendererForRoute(path)
  },
  { immediate: true }
)

const authStore = useAuthStore()
const uiStore = useUIStore()
const { t } = useLanguage()
const { canViewSettingsSubtab } = useAdminAccess()

useTrainingBuilderSidebar()

/** Inline expand control exists on MindMate, MindGraph, Showcase, Voice Notes, Learning Space, and Course Builder. */
const showCollapsedSidebarExpand = computed(
  () =>
    uiStore.sidebarCollapsed &&
    !isTrainingBuilderPath(route.path) &&
    !route.path.startsWith('/mindmate') &&
    !route.path.startsWith('/mindgraph') &&
    !route.path.startsWith('/showcase') &&
    !route.path.startsWith('/voice-notes') &&
    !route.path.startsWith('/learning-space')
)

const isGuest = computed(() => !authStore.isAuthenticated)

/** Full-bleed views: national dashboard map. */
const hideAppSidebar = computed(
  () =>
    certExamLock.value ||
    (isAdminPublicDashboardRoute(route) && canViewSettingsSubtab('public_dashboard'))
)

/** The public certificate lookup is usable without signing in. */
const shouldBlurGuestMain = computed(() => isGuest.value && route.name !== 'CertificateVerify')

/**
 * Overlay ICP when it would steal chat/canvas viewport:
 * MindGraph landing sheen, and MindMate full-page (composer already has bottom inset).
 */
const overlayIcpOnLanding = computed(
  () => route.path.startsWith('/mindgraph') || route.path.startsWith('/mindmate')
)

/** Course builder uses the full canvas; the filing number stays on other pages. */
const showIcpFooter = computed(
  () => !isTeacherOffline() && !hideAppSidebar.value && !isTrainingBuilderPath(route.path)
)
</script>

<template>
  <div class="main-layout">
    <AppSidebar v-if="!hideAppSidebar" />

    <!-- Main content (blurred for guests; sidebar stays clear) -->
    <main
      class="main-content relative flex-1 flex flex-col min-w-0 overflow-hidden transition-all duration-300 ease-in-out"
    >
      <div
        v-if="showCollapsedSidebarExpand && !hideAppSidebar"
        class="main-sidebar-expand-bar h-14 px-4 flex items-center border-b border-stone-200 bg-white shrink-0"
      >
        <el-button
          text
          circle
          class="main-sidebar-expand-btn"
          :title="t('sidebar.expandSidebar')"
          :aria-label="t('sidebar.expandSidebar')"
          @click="uiStore.toggleSidebar()"
        >
          <PanelLeftOpen class="w-4.5 h-4.5" />
        </el-button>
      </div>
      <div
        :class="[
          'flex flex-1 flex-col min-h-0 min-w-0 overflow-hidden',
          shouldBlurGuestMain ? 'blur-sm pointer-events-none select-none' : '',
        ]"
      >
        <div class="main-slot flex-1 min-h-0 min-w-0 flex flex-col overflow-hidden">
          <slot />
        </div>
        <div
          v-if="showIcpFooter"
          class="icp-footer"
          :class="{ 'icp-footer--overlay': overlayIcpOnLanding }"
        >
          京ICP备2025126228号
        </div>
      </div>

      <div
        v-if="shouldBlurGuestMain"
        class="absolute inset-0 z-10 flex items-center justify-center bg-gray-50/60 dark:bg-gray-900/60 backdrop-blur-[2px]"
      >
        <div class="text-center px-4 max-w-sm">
          <div
            class="w-10 h-10 rounded-full bg-stone-100 dark:bg-stone-800 flex items-center justify-center mx-auto mb-2"
          >
            <Lock class="w-5 h-5 text-stone-400" />
          </div>
          <p class="text-sm text-stone-500 dark:text-stone-400">
            <I18nText k="app.guestMainLoginPrompt" />
          </p>
        </div>
      </div>
    </main>
  </div>
</template>

<style>
html:has(.main-layout),
html:has(.main-layout) body,
html:has(.main-layout) #app {
  height: 100%;
  height: var(--mg-vvh, 100dvh);
  max-height: var(--mg-vvh, 100dvh);
  overflow: hidden;
}
</style>

<style scoped>
.main-layout {
  display: flex;
  width: 100%;
  height: 100%;
  max-height: var(--mg-vvh, 100dvh);
  overflow: hidden;
}

.main-slot {
  flex: 1 1 0;
}

/* Slot content (pages) must fill and shrink for internal scroll to work */
.main-slot > * {
  flex: 1 1 0;
  min-height: 0;
  min-width: 0;
  overflow: hidden;
}

/* ICP Footer - compact reserved strip (or overlay on mindmate/mindgraph) */
.icp-footer {
  flex-shrink: 0;
  padding: 4px 8px;
  padding-bottom: max(4px, env(safe-area-inset-bottom, 0px));
  text-align: center;
  font-size: 11px;
  line-height: 1.2;
  color: #999;
  user-select: none;
  pointer-events: none;
}

/* Landing / MindMate: sit over the page edge (main is relative) */
.icp-footer--overlay {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 2;
  background: transparent;
  padding-top: 2px;
  padding-bottom: max(2px, env(safe-area-inset-bottom, 0px));
}

.main-sidebar-expand-btn {
  --el-button-text-color: #57534e;
  --el-button-hover-text-color: #1c1917;
  --el-button-hover-bg-color: #f5f5f4;
  font-weight: 500;
}
</style>
