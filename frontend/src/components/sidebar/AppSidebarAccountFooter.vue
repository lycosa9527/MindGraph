<script setup lang="ts">
/**
 * Sidebar bottom: login CTA or user menu with account actions.
 */
import { computed, inject, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'

import {
  AudioLines,
  BookOpen,
  ChevronDown,
  Coins,
  Flame,
  Gift,
  LayoutGrid,
  Link2,
  LogIn,
  LogOut,
  MessageCircle,
  Presentation,
  Route,
  Settings,
  Share2,
  Star,
  Upload,
} from '@lucide/vue'

import AuthContactConsultModal from '@/components/auth/AuthContactConsultModal.vue'
import I18nText from '@/components/common/I18nText.vue'
import DemoModePicker from '@/components/demo/DemoModePicker.vue'
import DemoStage from '@/components/demo/DemoStage.vue'
import QuickRegisterModal from '@/components/mindgraph/QuickRegisterModal.vue'
import SidebarOrgName from '@/components/sidebar/SidebarOrgName.vue'
import UserDropdownCourseDialog from '@/components/sidebar/UserDropdownCourseDialog.vue'
import UserDropdownCourseItems from '@/components/sidebar/UserDropdownCourseItems.vue'
import { useLibraryDemo } from '@/composables/demo/useLibraryDemo'
import { useDiagramImport } from '@/composables/editor/useDiagramImport'
import { appSidebarInjectionKey } from '@/composables/sidebar/useAppSidebar'
import { toggleQuickAccessRemote } from '@/composables/sidebar/useQuickAccessRemote'
import { useSidebarThinkingCoinTaskPromo } from '@/composables/sidebar/useSidebarThinkingCoinTaskPromo'
import { refreshUserDropdownMenu } from '@/composables/sidebar/useUserDropdownMenu'
import { usePwaInstall } from '@/composables/usePwaInstall'
import { useVoiceNotesStore } from '@/stores/voiceNotes'
import { isMindGraphLandingPath } from '@/utils/canvasBackNavigation'

withDefaults(
  defineProps<{
    /** Avatar dropdown only — used where the sidebar itself is not on screen. */
    menuOnly?: boolean
  }>(),
  { menuOnly: false }
)

const sidebarCtx = inject(appSidebarInjectionKey)
if (!sidebarCtx) {
  throw new Error('AppSidebarAccountFooter must be used inside AppSidebar')
}
const s = reactive(sidebarCtx)
function onUserMenuVisible(open: boolean): void {
  if (open) void refreshUserDropdownMenu()
}
const route = useRoute()
const voiceNotesStore = useVoiceNotesStore()
const showShareSiteModal = ref(false)
const showContactModal = ref(false)
const { triggerImport } = useDiagramImport()
const { openPicker: openDemoMode } = useLibraryDemo()
const showMindGraphGalleryImport = computed(() => isMindGraphLandingPath(route.path))
const { showPwaInstall, handlePwaInstall } = usePwaInstall((key) => s.t(key))
const { promoTitle, promoReward, taskPromoKey, showInviteAccent } = useSidebarThinkingCoinTaskPromo(
  sidebarCtx.thinkingCoinEarnTasks
)

const PLATFORM_QUICK_GUIDE_URL = 'https://365.kdocs.cn/l/caSETdpB0Akg'

function openPlatformQuickGuide(): void {
  window.open(PLATFORM_QUICK_GUIDE_URL, '_blank', 'noopener,noreferrer')
}

function openContactConsult(): void {
  showContactModal.value = true
}

function handleVoiceNotes(): void {
  void voiceNotesStore.enableAndOpen()
}
</script>

<template>
  <div
    class="sidebar-account-footer border-t border-stone-100 relative shrink-0"
    :class="{ 'sidebar-account-footer--compact': menuOnly }"
  >
    <!-- Not authenticated: Show login button -->
    <template v-if="!s.isAuthenticated">
      <div :class="s.isCollapsed ? 'p-2 flex flex-col gap-2' : 'p-4 flex flex-col gap-2'">
        <el-button
          v-if="!s.isCollapsed"
          type="primary"
          class="login-btn w-full"
          @click="s.openLoginModal"
        >
          <I18nText k="auth.loginRegister" />
        </el-button>
        <el-button
          v-else
          type="primary"
          circle
          class="login-btn-collapsed w-full"
          @click="s.openLoginModal"
        >
          <LogIn class="w-4 h-4" />
        </el-button>
      </div>
    </template>

    <!-- Authenticated: Show user info with dropdown -->
    <template v-else>
      <!-- Thinking coins widget (trial org members) -->
      <div
        v-if="s.thinkingCoinsEligible && !menuOnly"
        :class="s.isCollapsed ? 'px-2 pt-2' : 'px-2.5 pt-2.5 pb-2'"
      >
        <div
          v-if="!s.isCollapsed"
          class="tc-sidebar-widget"
          role="button"
          tabindex="0"
          @click="s.openThinkingCoinsUpgrade()"
          @keydown.enter="s.openThinkingCoinsUpgrade()"
          @keydown.space.prevent="s.openThinkingCoinsUpgrade()"
        >
          <div class="flex items-center justify-between gap-2.5">
            <div class="tc-balance-label min-w-0">
              <span class="leading-tight truncate">
                <span class="text-xs font-medium text-stone-600"
                  ><I18nText k="thinkingCoins.balanceUnit" />:</span
                >
                <span class="text-base font-bold tabular-nums tracking-tight text-stone-900">
                  {{ s.thinkingCoinsBalanceFormatted }}
                </span>
              </span>
            </div>
            <div
              class="tc-upgrade-orbit shrink-0"
              @click.stop
            >
              <span
                class="tc-upgrade-orbit__ring"
                aria-hidden="true"
              />
              <button
                type="button"
                class="tc-sidebar-upgrade"
                @click="s.openThinkingCoinsUpgradeSchool()"
              >
                <Star class="h-3 w-3 fill-current" />
                <I18nText k="thinkingCoins.upgrade" />
              </button>
            </div>
          </div>
          <div
            class="tc-sidebar-promo mt-2.5 flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left"
          >
            <Gift class="h-4 w-4 shrink-0 text-orange-500" />
            <div class="tc-task-promo-viewport min-w-0 flex-1">
              <Transition
                name="tc-task-fade"
                mode="out-in"
              >
                <span
                  :key="taskPromoKey"
                  class="tc-task-promo-line block truncate text-xs font-medium text-stone-700"
                >
                  {{ promoTitle }}
                </span>
              </Transition>
            </div>
            <Transition
              name="tc-task-fade"
              mode="out-in"
            >
              <Flame
                v-if="showInviteAccent"
                :key="`${taskPromoKey}-flame`"
                class="h-4 w-4 shrink-0 text-orange-500"
              />
              <span
                v-else
                :key="`${taskPromoKey}-reward`"
                class="shrink-0 text-xs font-bold tabular-nums text-orange-500"
              >
                +{{ promoReward }}
              </span>
            </Transition>
          </div>
        </div>
        <el-tooltip
          v-else
          :content="`${s.t('thinkingCoins.balanceUnit')}: ${s.thinkingCoinsBalanceFormatted}`"
          placement="right"
        >
          <button
            type="button"
            class="tc-sidebar-collapsed-btn flex w-full items-center justify-center rounded-xl bg-white p-2.5 shadow-[0_1px_2px_rgba(28,25,23,0.05),0_4px_14px_rgba(28,25,23,0.06)] transition-colors hover:bg-amber-50"
            @click="s.openThinkingCoinsUpgrade()"
          >
            <Coins class="h-5 w-5 text-amber-600" />
          </button>
        </el-tooltip>
      </div>

      <el-dropdown
        v-if="!menuOnly"
        trigger="click"
        placement="top-end"
        popper-class="user-dropdown-popper"
        :popper-options="{
          modifiers: [
            { name: 'offset', options: { offset: [0, 8] } },
            { name: 'flip', options: { fallbackPlacements: [] } },
          ],
        }"
        class="user-dropdown w-full"
        @visible-change="onUserMenuVisible"
      >
        <div
          class="user-dropdown-trigger flex items-center justify-between cursor-pointer hover:bg-[#f3f4f6] transition-colors px-3 py-2.5 w-full"
          :class="{ 'user-dropdown-trigger--collapsed': s.isCollapsed }"
        >
          <div class="user-dropdown-identity flex items-center min-w-0 flex-1">
            <el-badge
              :value="0"
              :hidden="true"
              class="shrink-0"
            >
              <el-avatar
                :size="s.isCollapsed ? 32 : 40"
                :src="s.userAvatarSrc || undefined"
                class="bg-stone-200 text-2xl mg-user-avatar-emoji"
              >
                {{ s.userAvatar }}
              </el-avatar>
            </el-badge>
            <div
              v-if="!s.isCollapsed"
              class="ml-3 min-w-0 flex-1"
            >
              <div class="flex items-center gap-1.5 min-w-0">
                <div class="text-sm font-medium text-stone-900 truncate leading-tight min-w-0">
                  {{ s.userName }}
                </div>
                <span
                  v-if="s.userRolePill"
                  class="role-pill shrink-0 text-[10px] font-medium"
                  :class="[
                    s.userRolePill.bgClass,
                    s.userRolePill.textClass,
                    s.userRolePill.borderClass,
                  ]"
                >
                  <I18nText
                    v-if="s.userRolePill.labelKey"
                    :k="s.userRolePill.labelKey"
                    dense
                    align="center"
                  />
                  <template v-else>{{ s.userRolePill.label }}</template>
                </span>
              </div>
              <SidebarOrgName />
            </div>
          </div>
          <ChevronDown
            v-if="!s.isCollapsed"
            class="w-4 h-4 text-stone-400 shrink-0 ml-2"
          />
        </div>
        <template #dropdown>
          <el-dropdown-menu class="user-dropdown-menu max-h-[min(420px,70vh)] overflow-y-auto">
            <el-dropdown-item
              v-if="showMindGraphGalleryImport"
              @click="triggerImport"
            >
              <Upload class="w-4 h-4 mr-2" />
              <I18nText k="mindgraphLanding.import" />
            </el-dropdown-item>
            <el-dropdown-item
              v-if="s.isAdminOrManager && s.registrationEnabled"
              @click="showShareSiteModal = true"
            >
              <Share2 class="w-4 h-4 mr-2" />
              <I18nText k="landing.international.shareSite" />
            </el-dropdown-item>
            <el-dropdown-item @click="toggleQuickAccessRemote">
              <LayoutGrid class="w-4 h-4 mr-2" />
              <I18nText k="sidebar.quickAccessRemote" />
            </el-dropdown-item>
            <el-dropdown-item @click="openDemoMode">
              <Presentation class="w-4 h-4 mr-2" />
              <I18nText k="sidebar.demo.menu" />
            </el-dropdown-item>
            <el-dropdown-item
              divided
              @click="s.openAccountModal"
            >
              <Settings class="w-4 h-4 mr-2" />
              <I18nText k="sidebar.settings" />
            </el-dropdown-item>
            <el-dropdown-item @click="handleVoiceNotes">
              <AudioLines class="w-4 h-4 mr-2" />
              <I18nText k="auth.voiceNotes" />
            </el-dropdown-item>
            <el-dropdown-item @click="s.openProductRoadmapModal">
              <Route class="w-4 h-4 mr-2" />
              <I18nText k="auth.productRoadmap" />
            </el-dropdown-item>
            <el-dropdown-item
              v-if="showPwaInstall"
              @click="handlePwaInstall"
            >
              <Link2 class="w-4 h-4 mr-2" />
              <I18nText k="auth.downloadDesktopShortcut" />
            </el-dropdown-item>
            <el-dropdown-item @click="openPlatformQuickGuide">
              <BookOpen class="w-4 h-4 mr-2" />
              <I18nText k="auth.platformQuickGuide" />
            </el-dropdown-item>
            <el-dropdown-item @click="openContactConsult">
              <MessageCircle class="w-4 h-4 mr-2" />
              <I18nText k="auth.landing.navContact" />
            </el-dropdown-item>
            <UserDropdownCourseItems />
            <el-dropdown-item
              divided
              class="user-dropdown-item--logout"
              @click="s.handleLogout"
            >
              <LogOut class="w-4 h-4 mr-2" />
              <I18nText k="auth.logout" />
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>

      <!-- Floating chip when the sidebar itself is not on the page. -->
      <el-dropdown
        v-else
        trigger="click"
        placement="top-end"
        popper-class="user-dropdown-popper"
        :popper-options="{
          modifiers: [{ name: 'offset', options: { offset: [0, 8] } }],
        }"
        class="user-dropdown-collapsed"
        @visible-change="onUserMenuVisible"
      >
        <el-badge
          :value="0"
          :hidden="true"
        >
          <el-button
            text
            circle
            class="toggle-btn"
          >
            <el-avatar
              :size="32"
              :src="s.userAvatarSrc || undefined"
              class="bg-stone-200 text-xl mg-user-avatar-emoji"
            >
              {{ s.userAvatar }}
            </el-avatar>
          </el-button>
        </el-badge>
        <template #dropdown>
          <el-dropdown-menu class="user-dropdown-menu max-h-[min(420px,70vh)] overflow-y-auto">
            <el-dropdown-item
              v-if="showMindGraphGalleryImport"
              @click="triggerImport"
            >
              <Upload class="w-4 h-4 mr-2" />
              <I18nText k="mindgraphLanding.import" />
            </el-dropdown-item>
            <el-dropdown-item
              v-if="s.isAdminOrManager && s.registrationEnabled"
              @click="showShareSiteModal = true"
            >
              <Share2 class="w-4 h-4 mr-2" />
              <I18nText k="landing.international.shareSite" />
            </el-dropdown-item>
            <el-dropdown-item @click="toggleQuickAccessRemote">
              <LayoutGrid class="w-4 h-4 mr-2" />
              <I18nText k="sidebar.quickAccessRemote" />
            </el-dropdown-item>
            <el-dropdown-item @click="openDemoMode">
              <Presentation class="w-4 h-4 mr-2" />
              <I18nText k="sidebar.demo.menu" />
            </el-dropdown-item>
            <el-dropdown-item
              divided
              @click="s.openAccountModal"
            >
              <Settings class="w-4 h-4 mr-2" />
              <I18nText k="sidebar.settings" />
            </el-dropdown-item>
            <el-dropdown-item @click="handleVoiceNotes">
              <AudioLines class="w-4 h-4 mr-2" />
              <I18nText k="auth.voiceNotes" />
            </el-dropdown-item>
            <el-dropdown-item @click="s.openProductRoadmapModal">
              <Route class="w-4 h-4 mr-2" />
              <I18nText k="auth.productRoadmap" />
            </el-dropdown-item>
            <el-dropdown-item
              v-if="showPwaInstall"
              @click="handlePwaInstall"
            >
              <Link2 class="w-4 h-4 mr-2" />
              <I18nText k="auth.downloadDesktopShortcut" />
            </el-dropdown-item>
            <el-dropdown-item @click="openPlatformQuickGuide">
              <BookOpen class="w-4 h-4 mr-2" />
              <I18nText k="auth.platformQuickGuide" />
            </el-dropdown-item>
            <el-dropdown-item @click="openContactConsult">
              <MessageCircle class="w-4 h-4 mr-2" />
              <I18nText k="auth.landing.navContact" />
            </el-dropdown-item>
            <UserDropdownCourseItems />
            <el-dropdown-item
              divided
              class="user-dropdown-item--logout"
              @click="s.handleLogout"
            >
              <LogOut class="w-4 h-4 mr-2" />
              <I18nText k="auth.logout" />
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </template>

    <QuickRegisterModal v-model="showShareSiteModal" />
    <AuthContactConsultModal v-model="showContactModal" />
    <UserDropdownCourseDialog v-if="s.isAuthenticated" />
    <DemoModePicker v-if="s.isAuthenticated" />
    <DemoStage v-if="s.isAuthenticated" />
  </div>
</template>

<style scoped>
.sidebar-account-footer {
  flex-shrink: 0;
  padding-bottom: env(safe-area-inset-bottom, 0px);
}

.sidebar-account-footer--compact {
  border-top-width: 0;
  background: transparent;
}

@media (max-height: 800px) {
  .tc-sidebar-promo {
    display: none;
  }

  .user-dropdown-trigger {
    padding-top: 0.5rem;
    padding-bottom: 0.5rem;
  }
}

.user-dropdown-trigger--collapsed {
  justify-content: center;
  padding: 8px;
}

.user-dropdown-trigger--collapsed .user-dropdown-identity {
  flex: none;
  justify-content: center;
}

.tc-sidebar-collapsed-btn {
  appearance: none;
  border: 0;
  outline: none;
  background: #fff;
}

@media (max-height: 640px) {
  .tc-sidebar-widget {
    padding: 0.375rem 0.5rem;
  }

  :deep(.el-avatar) {
    width: 32px !important;
    height: 32px !important;
  }
}

/* Login button - Swiss Design style */
.login-btn {
  --el-button-bg-color: #1c1917;
  --el-button-border-color: #1c1917;
  --el-button-hover-bg-color: #292524;
  --el-button-hover-border-color: #292524;
  --el-button-active-bg-color: #0c0a09;
  --el-button-active-border-color: #0c0a09;
  font-weight: 500;
}

.login-btn-collapsed {
  --el-button-bg-color: #1c1917;
  --el-button-border-color: #1c1917;
  --el-button-hover-bg-color: #292524;
  --el-button-hover-border-color: #292524;
}

.toggle-btn {
  --el-button-text-color: #78716c;
  --el-button-hover-text-color: #1c1917;
  --el-button-hover-bg-color: #e7e5e4;
}

/* Avatar styling - Swiss Design style */
.user-dropdown :deep(.el-avatar) {
  --el-avatar-bg-color: #e7e5e4;
  color: #1c1917;
  font-weight: normal;
}

.user-dropdown-collapsed :deep(.el-avatar) {
  --el-avatar-bg-color: #e7e5e4;
  color: #1c1917;
  font-weight: normal;
}

.user-dropdown {
  width: 100%;
}

.tc-sidebar-widget {
  min-width: 0;
  padding: 0.625rem 0.75rem;
  border-radius: 1rem;
  background: #ffffff;
  box-shadow:
    0 1px 2px rgba(28, 25, 23, 0.05),
    0 4px 14px rgba(28, 25, 23, 0.06);
  cursor: pointer;
  transition: background 0.12s ease;
}

.tc-sidebar-widget:hover {
  background: #fafaf9;
}

.tc-sidebar-widget:focus-visible {
  outline: 2px solid #d6d3d1;
  outline-offset: 2px;
}

.tc-balance-label {
  margin: 0;
  padding: 0;
  text-align: left;
  font: inherit;
  color: inherit;
}

.tc-balance-label:focus-visible {
  outline: none;
}

.tc-sidebar-promo {
  background: #fff8eb;
  border: none;
  font: inherit;
  color: inherit;
}

.tc-upgrade-orbit {
  position: relative;
  display: inline-flex;
  padding: 2px;
  border-radius: 9999px;
  overflow: hidden;
  isolation: isolate;
}

.tc-upgrade-orbit__ring {
  position: absolute;
  inset: -120%;
  z-index: 0;
  background: conic-gradient(
    from 0deg,
    #ef4444 0deg,
    #f97316 52deg,
    #eab308 104deg,
    #22c55e 156deg,
    #06b6d4 208deg,
    #3b82f6 260deg,
    #a855f7 312deg,
    #ef4444 360deg
  );
  animation: tc-upgrade-rainbow-travel 2.8s linear infinite;
}

.tc-sidebar-upgrade {
  position: relative;
  z-index: 1;
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  border: none;
  border-radius: 9999px;
  padding: 0.3125rem 0.6875rem;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.2;
  color: #fff;
  background: linear-gradient(135deg, #f59e0b 0%, #ea580c 100%);
  box-shadow: 0 1px 2px rgba(234, 88, 12, 0.2);
  cursor: pointer;
  transition:
    transform 0.12s ease,
    box-shadow 0.12s ease;
}

.tc-upgrade-orbit:hover .tc-sidebar-upgrade {
  transform: translateY(-1px);
  box-shadow: 0 3px 8px rgba(234, 88, 12, 0.25);
}

@keyframes tc-upgrade-rainbow-travel {
  to {
    transform: rotate(360deg);
  }
}

@media (prefers-reduced-motion: reduce) {
  .tc-upgrade-orbit__ring {
    animation: none;
    inset: 0;
    background: linear-gradient(90deg, #f59e0b, #ea580c);
  }
}

.tc-task-promo-viewport {
  position: relative;
  height: 1.125rem;
  overflow: hidden;
}

.tc-task-promo-line {
  line-height: 1.125rem;
}

.tc-task-fade-enter-active,
.tc-task-fade-leave-active {
  transition:
    opacity 0.28s ease,
    transform 0.28s ease;
}

.tc-task-fade-enter-from {
  opacity: 0;
  transform: translateY(4px);
}

.tc-task-fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

@media (prefers-reduced-motion: reduce) {
  .tc-task-fade-enter-active,
  .tc-task-fade-leave-active {
    transition: opacity 0.12s ease;
  }

  .tc-task-fade-enter-from,
  .tc-task-fade-leave-to {
    transform: none;
  }
}
</style>

<!-- Teleported popper — Swiss (matches MindGraphLanguageSwitcher / canvas-more-apps) -->
<style>
.user-dropdown-popper.el-popper {
  box-sizing: border-box !important;
  width: max-content !important;
  max-width: min(280px, calc(100vw - 24px)) !important;
  min-width: 0 !important;
  padding: 4px !important;
  border: 1px solid #e7e5e4 !important;
  border-radius: 10px !important;
  box-shadow:
    0 4px 6px -1px rgba(0, 0, 0, 0.07),
    0 2px 4px -2px rgba(0, 0, 0, 0.05) !important;
  overflow: hidden !important;
}

.dark .user-dropdown-popper.el-popper {
  border-color: #374151 !important;
  box-shadow:
    0 4px 6px -1px rgba(0, 0, 0, 0.25),
    0 2px 4px -2px rgba(0, 0, 0, 0.18) !important;
}

.user-dropdown-popper .el-popper__arrow {
  left: auto !important;
  right: 16px !important;
}

.user-dropdown-popper .user-dropdown-menu.el-dropdown-menu {
  width: max-content !important;
  max-width: 100% !important;
  box-sizing: border-box !important;
  padding: 0 !important;
  margin: 0 !important;
  border: none !important;
  background: transparent !important;
  overflow-x: hidden !important;
  scrollbar-gutter: stable;
}

.user-dropdown-popper .el-dropdown-menu__item {
  display: flex !important;
  align-items: center;
  padding: 8px 14px !important;
  font-size: 13px;
  font-weight: 500;
  color: #44403c;
  border-radius: 6px;
  line-height: 1.4;
  letter-spacing: 0.01em;
  max-width: 100%;
  box-sizing: border-box;
  overflow-wrap: anywhere;
  transition:
    background 0.12s,
    color 0.12s;
}

.user-dropdown-popper .el-dropdown-menu__item:hover,
.user-dropdown-popper .el-dropdown-menu__item:focus {
  background: #f5f5f4 !important;
  color: #1c1917 !important;
}

.user-dropdown-popper .el-dropdown-menu__item:active {
  background: #e7e5e4 !important;
}

.user-dropdown-popper .el-dropdown-menu__item svg {
  flex-shrink: 0;
}

.dark .user-dropdown-popper .el-dropdown-menu__item {
  color: #d6d3d1;
}

.dark .user-dropdown-popper .el-dropdown-menu__item:hover,
.dark .user-dropdown-popper .el-dropdown-menu__item:focus {
  background: #374151 !important;
  color: #f9fafb !important;
}

.dark .user-dropdown-popper .el-dropdown-menu__item:active {
  background: #4b5563 !important;
}

.user-dropdown-popper .el-dropdown-menu__item.is-divided {
  border-top: 1px solid #f3f4f6;
  margin-top: 2px;
  padding-top: 10px;
}

.dark .user-dropdown-popper .el-dropdown-menu__item.is-divided {
  border-top-color: #4b5563;
}

.user-dropdown-popper .user-dropdown-item--logout {
  color: #dc2626;
}

.user-dropdown-popper .user-dropdown-item--logout:hover,
.user-dropdown-popper .user-dropdown-item--logout:focus {
  background: #fef2f2 !important;
  color: #b91c1c !important;
}

.dark .user-dropdown-popper .user-dropdown-item--logout {
  color: #f87171;
}

.dark .user-dropdown-popper .user-dropdown-item--logout:hover,
.dark .user-dropdown-popper .user-dropdown-item--logout:focus {
  background: rgba(127, 29, 29, 0.35) !important;
  color: #fecaca !important;
}
</style>
