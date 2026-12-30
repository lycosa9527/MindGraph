<script setup lang="ts">
/**
 * AppSidebar - Collapsible sidebar with inline accordion panels
 * Each module can expand its history panel below; only one panel open at a time.
 * Workshop mode hides admin items and fills remaining space.
 */
import { computed, inject, onBeforeUnmount, provide, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { ElButton } from 'element-plus'

import { PanelLeftClose, PanelLeftOpen } from '@lucide/vue'

import LoginModal from '@/components/auth/LoginModal.vue'
import ProductRoadmapModal from '@/components/auth/ProductRoadmapModal.vue'
import ThinkingCoinsModal from '@/components/auth/ThinkingCoinsModal.vue'
import I18nText from '@/components/common/I18nText.vue'
import UserSettingsModal from '@/components/settings/UserSettingsModal.vue'
import OctoberUpdateModal from '@/components/training/OctoberUpdateModal.vue'
import { eventBus } from '@/composables/core/useEventBus'
import {
  seminarFaceChatDocked,
  setSeminarFaceChatDocked,
} from '@/composables/mindmate/seminarFaceChatDock'
import { appSidebarInjectionKey, useAppSidebar } from '@/composables/sidebar/useAppSidebar'
import { useLogoSiteQrHover } from '@/composables/sidebar/useLogoSiteQrHover'
import { isTrainingInlineHost } from '@/composables/training/trainingInlineHost'
import { TRAINING_LOCK_SCOPE, registerTrainingUiLock } from '@/composables/training/trainingUiLock'
import type { TrainingModalKey } from '@/config/trainingUiTargets'
import { useUIStore } from '@/stores/ui'
import { isTeacherOffline } from '@/teacher/runtime'
import { isTrainingBuilderPath } from '@/utils/trainingClient'

import AppSidebarAccountFooter from './AppSidebarAccountFooter.vue'
import AppSidebarNav from './AppSidebarNav.vue'
import LogoQrScanModal from './LogoQrScanModal.vue'
import SeminarFaceChatNotesDock from './SeminarFaceChatNotesDock.vue'

const props = defineProps<{
  /** Set by the course slide frame. Absent on the real app sidebar. */
  collapsed?: boolean
}>()

const emit = defineEmits<{
  toggleCollapsed: []
}>()

const teacherOffline = isTeacherOffline()
const sidebar = useAppSidebar()
const uiStore = useUIStore()
const route = useRoute()
const inline = isTrainingInlineHost()
let panelBeforeFaceNotes: string | null = null

watch(seminarFaceChatDocked, (docked) => {
  if (inline) return
  if (docked) {
    panelBeforeFaceNotes = sidebar.expandedPanel.value
    sidebar.expandedPanel.value = null
    if (uiStore.sidebarCollapsed) uiStore.setSidebarCollapsed(false)
    return
  }
  if (sidebar.expandedPanel.value == null) {
    sidebar.expandedPanel.value = panelBeforeFaceNotes
  }
})
/** Course builder hosts the toggle in its own header. */
const sidebarOwnsCollapse = computed(() => inline || !isTrainingBuilderPath(route.path))
const lockScope = inject(TRAINING_LOCK_SCOPE, '')
const localCollapsed = ref(false)
const isClosed = computed(() => {
  if (!inline) return sidebar.isCollapsed.value
  return props.collapsed ?? localCollapsed.value
})
const faceNotesDocked = computed(() => seminarFaceChatDocked.value && !inline && !isClosed.value)
const brandHovered = ref(false)
const showCollapsedLogoExpand = computed(
  () => isClosed.value && sidebarOwnsCollapse.value && brandHovered.value
)

function onBrandPointerEnter(): void {
  brandHovered.value = true
  onLogoPointerEnter()
}

function onBrandPointerLeave(): void {
  brandHovered.value = false
  onLogoPointerLeave()
}

function toggleCollapsed(): void {
  if (!inline) {
    sidebar.toggleSidebar()
    return
  }
  if (props.collapsed !== undefined) {
    emit('toggleCollapsed')
    return
  }
  localCollapsed.value = !localCollapsed.value
}

const providedSidebar = inline
  ? {
      ...sidebar,
      isCollapsed: isClosed,
      toggleSidebar: toggleCollapsed,
    }
  : sidebar
provide(appSidebarInjectionKey, providedSidebar)

const {
  showUserSettingsModal,
  userSettingsTab,
  showLoginModal,
  showThinkingCoinsModal,
  thinkingCoinsModalTab,
  showProductRoadmapModal,
  authStore,
  isAuthenticated,
  brandHeaderLayout,
  brandSubtitleKind,
  orgEditionLabel,
  orgEditionParams,
  orgEditionTooltip,
} = sidebar
const showOctoberUpdate = ref(false)

function openTrainingModal(key: TrainingModalKey): void {
  if (key === 'language-settings') {
    sidebar.openLanguageSettingsModal()
    return
  }
  if (key === 'account') {
    sidebar.openAccountModal()
    return
  }
  if (key === 'thinking-coins') {
    sidebar.openThinkingCoinsModal()
    return
  }
  if (key === 'login') {
    sidebar.openLoginModal()
    return
  }
  if (key === 'product-roadmap' || key === 'update-log') {
    sidebar.openProductRoadmapModal()
    return
  }
  if (key === 'october-update') {
    showOctoberUpdate.value = true
  }
}

const TRAINING_HOST_MODALS = new Set<TrainingModalKey>([
  'language-settings',
  'account',
  'thinking-coins',
  'product-roadmap',
  'update-log',
  'october-update',
  'login',
])
const TRAINING_MODAL_OWNER = 'AppSidebarTrainingModals'

function closeTrainingHostModals(): void {
  showUserSettingsModal.value = false
  showThinkingCoinsModal.value = false
  showProductRoadmapModal.value = false
  showOctoberUpdate.value = false
  showLoginModal.value = false
}

if (!inline) {
  eventBus.onWithOwner(
    'training:modal_open_requested',
    ({ key }) => {
      if (TRAINING_HOST_MODALS.has(key as TrainingModalKey)) {
        openTrainingModal(key as TrainingModalKey)
      }
    },
    TRAINING_MODAL_OWNER
  )
  eventBus.onWithOwner(
    'training:modal_close_requested',
    () => {
      closeTrainingHostModals()
    },
    TRAINING_MODAL_OWNER
  )
}

const {
  visible: showLogoQrScan,
  onPointerEnter: onLogoPointerEnter,
  onPointerLeave: onLogoPointerLeave,
  close: closeLogoQrScan,
  clearHoverCloseTimer,
  scheduleHoverClose,
} = useLogoSiteQrHover(() => !isClosed.value)

function onLogoClick(): void {
  if (showLogoQrScan.value) {
    return
  }
  sidebar.handleLogoClick()
}

watch(isClosed, (closed) => {
  brandHovered.value = false
  if (closed) closeLogoQrScan()
})

const releaseModalLocks = [
  registerTrainingUiLock({
    key: 'account',
    scope: lockScope,
    isOpen: () => showUserSettingsModal.value && userSettingsTab.value === 'account',
    setOpen: (open: boolean) => {
      if (open) sidebar.openAccountModal()
      else showUserSettingsModal.value = false
    },
  }),
  registerTrainingUiLock({
    key: 'language-settings',
    scope: lockScope,
    isOpen: () => showUserSettingsModal.value && userSettingsTab.value === 'language',
    setOpen: (open: boolean) => {
      if (open) sidebar.openLanguageSettingsModal()
      else showUserSettingsModal.value = false
    },
  }),
  registerTrainingUiLock({
    key: 'product-roadmap',
    scope: lockScope,
    isOpen: () => showProductRoadmapModal.value,
    setOpen: (open: boolean) => {
      showProductRoadmapModal.value = open
    },
  }),
  registerTrainingUiLock({
    key: 'update-log',
    scope: lockScope,
    isOpen: () => showProductRoadmapModal.value,
    setOpen: (open: boolean) => {
      showProductRoadmapModal.value = open
    },
  }),
  registerTrainingUiLock({
    key: 'october-update',
    scope: lockScope,
    isOpen: () => showOctoberUpdate.value,
    setOpen: (open: boolean) => {
      showOctoberUpdate.value = open
    },
  }),
  registerTrainingUiLock({
    key: 'thinking-coins',
    scope: lockScope,
    isOpen: () => showThinkingCoinsModal.value,
    setOpen: (open: boolean) => {
      if (open) sidebar.openThinkingCoinsModal()
      else showThinkingCoinsModal.value = false
    },
  }),
  registerTrainingUiLock({
    key: 'login',
    scope: lockScope,
    isOpen: () => showLoginModal.value,
    setOpen: (open: boolean) => {
      if (open) sidebar.openLoginModal()
      else showLoginModal.value = false
    },
  }),
]

onBeforeUnmount(() => {
  if (!inline) eventBus.removeAllListenersForOwner(TRAINING_MODAL_OWNER)
  for (const release of releaseModalLocks) release()
})
</script>

<template>
  <div
    class="app-sidebar bg-white flex flex-col h-full min-h-0 shrink-0 overflow-hidden"
    :class="[
      isClosed
        ? 'app-sidebar--collapsed w-(--mg-sidebar-collapsed-width) border-r border-stone-100'
        : 'w-(--mg-sidebar-width) border-r border-stone-100',
      { 'app-sidebar--face-notes': faceNotesDocked },
    ]"
  >
    <!-- Header: brand + collapse. Collapsed rail shows expand when the logo is hovered. -->
    <div
      class="sidebar-header flex items-center justify-between gap-2 border-b border-stone-200 min-w-0"
      :class="
        isClosed
          ? 'sidebar-header--collapsed'
          : brandHeaderLayout === 'compact'
            ? 'px-4 py-3'
            : 'px-4 py-2.5'
      "
    >
      <div class="brand-block min-w-0 flex-1">
        <div
          class="logo-link flex items-center min-w-0 cursor-pointer hover:opacity-80 transition-opacity"
          :class="brandHeaderLayout === 'compact' ? 'gap-2' : 'gap-2.5'"
          @pointerenter="onBrandPointerEnter"
          @pointerleave="onBrandPointerLeave"
          @focusin="brandHovered = true"
          @focusout="brandHovered = false"
          @click="onLogoClick"
        >
          <div
            class="brand-mark flex items-center justify-center shrink-0"
            :class="{ 'brand-mark--collapsed': isClosed }"
          >
            <el-button
              v-if="showCollapsedLogoExpand"
              text
              circle
              size="small"
              class="sidebar-header-collapse sidebar-header-expand shrink-0"
              :title="sidebar.t('sidebar.expandSidebar')"
              :aria-label="sidebar.t('sidebar.expandSidebar')"
              @click.stop="toggleCollapsed()"
            >
              <PanelLeftOpen class="w-4.5 h-4.5" />
            </el-button>
            <div
              v-else
              class="brand-logo bg-stone-900 flex items-center justify-center text-white font-semibold shrink-0"
              :class="
                brandHeaderLayout === 'compact' || isClosed
                  ? 'w-7 h-7 rounded-lg text-sm'
                  : 'w-10 h-10 rounded-xl text-lg'
              "
              aria-hidden="true"
            >
              M
            </div>
          </div>
          <span
            v-if="!isClosed && brandHeaderLayout === 'compact'"
            class="brand-title font-semibold text-lg text-stone-900 tracking-tight max-w-full"
          >
            <I18nText k="sidebar.brandTitle" />
          </span>
          <div
            v-else-if="!isClosed"
            class="brand-text flex flex-col items-start justify-center min-w-0 flex-1 text-left leading-none gap-0"
          >
            <span
              class="brand-title font-semibold text-lg text-stone-900 tracking-tight max-w-full"
            >
              <I18nText k="sidebar.brandTitle" />
            </span>
            <span
              v-if="isAuthenticated && orgEditionLabel"
              class="brand-subtitle text-xs text-stone-500 max-w-full -mt-px"
              :title="orgEditionTooltip || undefined"
            >
              <I18nText
                v-if="brandSubtitleKind === 'org_edition' && orgEditionParams"
                k="sidebar.orgEdition"
                :params="orgEditionParams"
              />
              <I18nText
                v-else
                k="sidebar.personalEdition"
              />
            </span>
          </div>
        </div>
      </div>
      <el-button
        v-if="sidebarOwnsCollapse && !isClosed"
        text
        circle
        size="small"
        class="sidebar-header-collapse shrink-0"
        :title="sidebar.t('sidebar.collapseSidebar')"
        :aria-label="sidebar.t('sidebar.collapseSidebar')"
        @click.stop="toggleCollapsed()"
      >
        <PanelLeftClose class="w-4.5 h-4.5" />
      </el-button>
    </div>

    <AppSidebarNav />
    <SeminarFaceChatNotesDock
      v-if="faceNotesDocked"
      @expand="setSeminarFaceChatDocked(false)"
    />
    <AppSidebarAccountFooter v-if="!teacherOffline" />

    <!-- Modals -->
    <UserSettingsModal
      v-model:visible="showUserSettingsModal"
      :initial-tab="userSettingsTab"
      @success="authStore.checkAuth()"
    />
    <LoginModal v-model:visible="showLoginModal" />
    <ProductRoadmapModal v-model:visible="showProductRoadmapModal" />
    <OctoberUpdateModal v-model:visible="showOctoberUpdate" />
    <ThinkingCoinsModal
      v-model:visible="showThinkingCoinsModal"
      :initial-tab="thinkingCoinsModalTab"
    />
    <LogoQrScanModal
      :visible="showLogoQrScan"
      @close="closeLogoQrScan"
      @hover-enter="clearHoverCloseTimer"
      @hover-leave="scheduleHoverClose"
    />
  </div>
</template>

<style scoped>
.app-sidebar {
  background: #fff;
  transition:
    width 300ms ease-in-out,
    min-width 300ms ease-in-out,
    max-width 300ms ease-in-out,
    border-color 300ms ease-in-out;
}

.app-sidebar--face-notes :deep(.sidebar-nav-scroll) {
  flex: 1 1 0;
  min-height: 0;
  overflow: hidden;
}

.app-sidebar--face-notes :deep(.sidebar-nav-main),
.app-sidebar--face-notes :deep(.sidebar-nav-rest) {
  flex: 0 0 auto;
  overflow: visible;
  min-height: auto;
}

.sidebar-header--collapsed {
  justify-content: center;
  box-sizing: border-box;
  height: 53px;
  min-height: 53px;
  padding: 12px 8px;
}

.sidebar-header--collapsed .brand-block {
  flex: none;
  display: flex;
  justify-content: center;
}

.brand-mark--collapsed {
  width: 28px;
  height: 28px;
}

.sidebar-header--collapsed .sidebar-header-expand.el-button {
  width: 28px;
  height: 28px;
  min-width: 28px;
  min-height: 28px;
  padding: 0;
}

.logo-link {
  text-decoration: none;
}

.logo-link:hover {
  text-decoration: none;
}

.sidebar-header-collapse {
  --el-button-text-color: #57534e;
  --el-button-hover-text-color: #1c1917;
  --el-button-hover-bg-color: #f5f5f4;
}

.brand-title,
.brand-subtitle {
  overflow: hidden;
  max-width: 100%;
}

.brand-title :deep(.i18n-label),
.brand-subtitle :deep(.i18n-label) {
  max-width: 100%;
}

.brand-title :deep(.i18n-label__primary),
.brand-title :deep(.i18n-label__secondary),
.brand-subtitle :deep(.i18n-label__primary),
.brand-subtitle :deep(.i18n-label__secondary) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
