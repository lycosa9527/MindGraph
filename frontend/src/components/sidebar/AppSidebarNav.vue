<script setup lang="ts">
/**
 * Sidebar feature navigation. MindGraph and MindMate history sits under the modules.
 */
import { computed, defineAsyncComponent, inject, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ElPopover } from 'element-plus'

import {
  BadgeCheck,
  BookOpen,
  Bot,
  ChevronDown,
  Clapperboard,
  FilePlus2,
  GraduationCap,
  History,
  LayoutGrid,
  MessagesSquare,
  PanelsTopLeft,
  Settings,
  UserPlus,
  Wand2,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import { useSeminarUnreadSummary } from '@/composables/mindmate/useSeminarUnreadSummary'
import { appSidebarInjectionKey } from '@/composables/sidebar/useAppSidebar'
import { isCanvasEditorPath } from '@/composables/sidebar/useCanvasSidebar'
import { useSidebarNavIconMotion } from '@/composables/sidebar/useSidebarNavIconMotion'
import { isTeacherOffline } from '@/teacher/runtime'

import CanvasSidebarHistoryFlyout from './CanvasSidebarHistoryFlyout.vue'
import CanvasSidebarNewDiagramDialog from './CanvasSidebarNewDiagramDialog.vue'
import DiscussLineIcon from './DiscussLineIcon.vue'
import FrostedFolderIcon from './FrostedFolderIcon.vue'
import LearningSpaceNavIcon from './LearningSpaceNavIcon.vue'
import MindMapNavIcon from './MindMapNavIcon.vue'
import SidebarRecentHistory from './SidebarRecentHistory.vue'

const LibraryCommentsHistory = defineAsyncComponent(() => import('./LibraryCommentsHistory.vue'))
const WorkshopChatHistory = defineAsyncComponent(() => import('./WorkshopChatHistory.vue'))
const ZhiHuiHistory = defineAsyncComponent(() => import('./ZhiHuiHistory.vue'))

const teacherOffline = isTeacherOffline()
const router = useRouter()
const route = useRoute()
const onCanvasEditor = computed(() => isCanvasEditorPath(route.path))
const mindGraphNavKey = computed(() =>
  onCanvasEditor.value ? 'sidebar.newDiagram' : 'sidebar.mindGraph'
)

const _raw = inject(appSidebarInjectionKey)
if (!_raw) {
  throw new Error('AppSidebarNav must be used inside AppSidebar')
}
const s = reactive(_raw)

const { seminarUnreadTotal } = useSeminarUnreadSummary()
const showMindmateHistory = computed(() => !teacherOffline && !s.isLearningSpaceStudent)
const showTeachingTasks = computed(
  () =>
    !teacherOffline &&
    s.isAuthenticated &&
    s.authStore.user?.role !== 'student' &&
    s.featureTeachingWorkspace
)
const mindmateUnreadLabel = computed(() => {
  const n = seminarUnreadTotal.value
  if (n <= 0) {
    return ''
  }
  return n > 99 ? '99+' : String(n)
})
const navIconSize = computed(() => (s.isCollapsed ? 22 : 18))
const libraryIconSize = 30
const navRoot = ref<HTMLElement | null>(null)
useSidebarNavIconMotion(navRoot)
const myLibraryOpen = computed(() => router.currentRoute.value.path === '/my-library')
const newDiagramPickerOpen = ref(false)

function openMyLibrary(): void {
  if (myLibraryOpen.value) {
    return
  }
  void router.push('/my-library')
}

function onMindGraphNavClick(): void {
  if (onCanvasEditor.value) {
    newDiagramPickerOpen.value = true
    return
  }
  s.setMode('mindgraph')
}
</script>

<template>
  <div
    ref="navRoot"
    class="sidebar-nav-scroll"
    :class="{
      'sidebar-nav-scroll--collapsed': s.isCollapsed,
      'sidebar-nav-scroll--workshop': s.workshopExpanded && !s.isCollapsed,
      'sidebar-nav-scroll--admin': s.managementPanelExpanded && !s.isCollapsed,
    }"
  >
    <div class="sidebar-nav-main">
      <!-- MindGraph then MindMate -->
      <div
        class="sidebar-nav-mind-section"
        :class="{
          'sidebar-nav-mind-section--expanded': s.showZhihuiNav && s.showPanel('zhihui'),
        }"
      >
        <I18nTooltip
          :k="mindGraphNavKey"
          primary-only
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <div
            class="nav-item"
            :class="
              onCanvasEditor
                ? { 'nav-item--collapsed': s.isCollapsed }
                : s.navItemClass('mindgraph')
            "
            @click="onMindGraphNavClick"
          >
            <FilePlus2
              v-if="onCanvasEditor"
              class="nav-icon"
              :size="navIconSize"
            />
            <MindMapNavIcon
              v-else
              class="nav-icon"
              :size="navIconSize"
              :filled="s.currentMode === 'mindgraph'"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label"
              ><I18nText
                :k="mindGraphNavKey"
                primary-only
            /></span>
          </div>
        </I18nTooltip>

        <ElPopover
          v-if="onCanvasEditor && s.isCollapsed"
          trigger="hover"
          placement="right-start"
          :show-after="80"
          :hide-after="160"
          :width="280"
          :offset="8"
          popper-class="canvas-history-flyout-popper"
        >
          <template #reference>
            <div
              class="nav-item nav-item--collapsed"
              data-canvas-history-nav
            >
              <History
                class="nav-icon"
                :size="navIconSize"
              />
            </div>
          </template>
          <CanvasSidebarHistoryFlyout />
        </ElPopover>

        <template v-if="!teacherOffline && !onCanvasEditor">
          <I18nTooltip
            v-if="!s.isLearningSpaceStudent && s.mindMateLabelKey"
            k="sidebar.mindMate"
            primary-only
            placement="right"
            :disabled="!s.isCollapsed"
          >
            <div
              class="nav-item"
              :class="s.navItemClass('mindmate')"
              @click="s.setMode('mindmate')"
            >
              <DiscussLineIcon
                class="nav-icon"
                :size="navIconSize"
                :filled="s.currentMode === 'mindmate'"
              />
              <span
                v-if="!s.isCollapsed"
                class="nav-label"
              >
                <I18nText
                  k="sidebar.mindMate"
                  primary-only
                />
                <span
                  v-if="mindmateUnreadLabel"
                  class="nav-item-badge"
                >
                  {{ mindmateUnreadLabel }}
                </span>
              </span>
            </div>
          </I18nTooltip>
          <el-tooltip
            v-else-if="!s.isLearningSpaceStudent"
            :content="s.mindMateNavLabel"
            placement="right"
            :disabled="!s.isCollapsed"
          >
            <div
              class="nav-item"
              :class="s.navItemClass('mindmate')"
              @click="s.setMode('mindmate')"
            >
              <DiscussLineIcon
                class="nav-icon"
                :size="navIconSize"
                :filled="s.currentMode === 'mindmate'"
              />
              <span
                v-if="!s.isCollapsed"
                class="nav-label"
              >
                {{ s.mindMateNavLabel }}
                <span
                  v-if="mindmateUnreadLabel"
                  class="nav-item-badge"
                >
                  {{ mindmateUnreadLabel }}
                </span>
              </span>
            </div>
          </el-tooltip>

          <el-tooltip
            v-if="s.isAuthenticated && s.authStore.user?.role !== 'student' && s.featureMindagent"
            content="MindAgent"
            placement="right"
            :disabled="!s.isCollapsed"
          >
            <button
              type="button"
              class="nav-item text-start"
              :class="s.navItemClass('mindagent')"
              aria-label="MindAgent"
              :aria-current="s.currentMode === 'mindagent' ? 'page' : undefined"
              @click="s.setMode('mindagent')"
            >
              <Bot
                class="nav-icon"
                :size="navIconSize"
              />
              <span
                v-if="!s.isCollapsed"
                class="nav-label"
                >MindAgent</span
              >
            </button>
          </el-tooltip>

          <!-- ZhiHui (智绘) — hidden from sidebar for now; /zhihui stays reachable -->
          <I18nTooltip
            v-if="!s.isLearningSpaceStudent && s.showZhihuiNav"
            k="sidebar.zhihui"
            placement="right"
            :disabled="!s.isCollapsed"
          >
            <div
              class="nav-item"
              :class="s.navItemClass('zhihui')"
              @click="s.setMode('zhihui')"
            >
              <Wand2
                class="nav-icon"
                :size="navIconSize"
              />
              <span
                v-if="!s.isCollapsed"
                class="nav-label"
                ><I18nText k="sidebar.zhihui"
              /></span>
            </div>
          </I18nTooltip>
          <transition name="panel-slide">
            <div
              v-if="!s.isLearningSpaceStudent && s.showZhihuiNav && s.showPanel('zhihui')"
              class="sidebar-panel sidebar-panel--fill"
            >
              <ZhiHuiHistory />
            </div>
          </transition>
        </template>
      </div>

      <div
        v-if="!teacherOffline && !onCanvasEditor"
        class="sidebar-nav-rest"
        :class="{
          'sidebar-nav-rest--below-history': s.showZhihuiNav && s.showPanel('zhihui'),
        }"
      >
        <I18nTooltip
          v-if="showTeachingTasks"
          k="canvas.web.workspace"
          primary-only
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <button
            type="button"
            class="nav-item"
            :class="s.navItemClass('teaching-workspace')"
            :aria-label="s.t('canvas.web.workspace')"
            :aria-current="s.currentMode === 'teaching-workspace' ? 'page' : undefined"
            @click="s.setMode('teaching-workspace')"
          >
            <PanelsTopLeft
              class="nav-icon"
              :size="navIconSize"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label"
            >
              <I18nText
                k="canvas.web.workspace"
                primary-only
              />
            </span>
          </button>
        </I18nTooltip>

        <I18nTooltip
          v-if="s.showLearningSpaceNav"
          k="sidebar.learningSpace"
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <div
            class="nav-item"
            :class="s.navItemClass('learning-space')"
            @click="s.setMode('learning-space')"
          >
            <LearningSpaceNavIcon
              class="nav-icon"
              :size="navIconSize"
              :filled="s.currentMode === 'learning-space'"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label"
              ><I18nText k="sidebar.learningSpace"
            /></span>
          </div>
        </I18nTooltip>

        <I18nTooltip
          v-if="!s.isLearningSpaceStudent && s.showTrainingNav"
          k="sidebar.training"
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <div
            class="nav-item"
            :class="s.navItemClass('training')"
            @click="s.setMode('training')"
          >
            <GraduationCap
              class="nav-icon"
              :size="navIconSize"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label admin-menu-title"
            >
              <I18nText k="sidebar.training" />
              <ChevronDown
                class="admin-expand-chevron"
                :class="{ 'admin-expand-chevron--open': s.trainingExpanded }"
              />
            </span>
          </div>
        </I18nTooltip>
        <transition name="admin-slide">
          <div
            v-if="
              !s.isLearningSpaceStudent && s.trainingExpanded && !s.isCollapsed && s.showTrainingNav
            "
            class="admin-subnav"
          >
            <button
              type="button"
              class="nav-subitem"
              :class="s.trainingSubItemClass('courses')"
              @click="s.navigateTrainingSub('courses')"
            >
              <I18nText k="sidebar.trainingCourses" />
            </button>
            <button
              v-if="s.canAuthorCourses"
              type="button"
              class="nav-subitem"
              :class="s.trainingSubItemClass('builder')"
              @click="s.navigateTrainingSub('builder')"
            >
              <I18nText k="sidebar.trainingBuilder" />
            </button>
          </div>
        </transition>

        <I18nTooltip
          v-if="!s.isLearningSpaceStudent && s.showCertificationNav"
          k="sidebar.certification"
          primary-only
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <div
            class="nav-item"
            :class="s.navItemClass('certification')"
            @click="s.setMode('certification')"
          >
            <BadgeCheck
              class="nav-icon"
              :size="navIconSize"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label admin-menu-title"
            >
              <I18nText
                k="sidebar.certification"
                primary-only
              />
              <ChevronDown
                class="admin-expand-chevron"
                :class="{ 'admin-expand-chevron--open': s.certificationExpanded }"
              />
            </span>
          </div>
        </I18nTooltip>
        <transition name="admin-slide">
          <div
            v-if="
              !s.isLearningSpaceStudent &&
              s.certificationExpanded &&
              !s.isCollapsed &&
              s.showCertificationNav
            "
            class="admin-subnav"
          >
            <button
              v-for="item in s.certificationItems"
              :key="item.name"
              type="button"
              class="nav-subitem"
              :class="{ 'is-active': item.active }"
              :aria-current="item.active ? 'page' : undefined"
              @click="$router.push(item.path)"
            >
              <I18nText :k="item.label" />
            </button>
          </div>
        </transition>

        <!-- Showcase -->
        <I18nTooltip
          v-if="!s.isLearningSpaceStudent && s.featureShowcase"
          k="sidebar.showcase"
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <div
            class="nav-item"
            :class="s.navItemClass('showcase')"
            @click="s.setMode('showcase')"
          >
            <LayoutGrid
              class="nav-icon"
              :size="navIconSize"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label"
              ><I18nText k="sidebar.showcase"
            /></span>
          </div>
        </I18nTooltip>

        <!-- Library -->
        <I18nTooltip
          v-if="!s.isLearningSpaceStudent && s.featureLibrary"
          k="sidebar.library"
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <div
            class="nav-item"
            :class="s.navItemClass('library')"
            @click="s.setMode('library')"
          >
            <BookOpen
              class="nav-icon"
              :size="navIconSize"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label"
              ><I18nText k="sidebar.library"
            /></span>
          </div>
        </I18nTooltip>
        <transition name="panel-slide">
          <div
            v-if="!s.isLearningSpaceStudent && s.featureLibrary && s.showPanel('library')"
            class="sidebar-panel"
          >
            <LibraryCommentsHistory />
          </div>
        </transition>

        <I18nTooltip
          v-if="!s.isLearningSpaceStudent && s.featureClipTeaching && s.hasOrganization"
          k="sidebar.clipTeaching"
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <div
            class="nav-item"
            :class="s.navItemClass('clip-teaching')"
            @click="s.setMode('clip-teaching')"
          >
            <Clapperboard
              class="nav-icon"
              :size="navIconSize"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label"
              ><I18nText k="sidebar.clipTeaching"
            /></span>
          </div>
        </I18nTooltip>

        <!-- Workshop Chat (研习社) — above 管理面板 -->
        <I18nTooltip
          v-if="!s.isLearningSpaceStudent && s.canAccessWorkshopChat"
          k="workshop.title"
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <div
            class="nav-item"
            :class="s.navItemClass('workshop-chat')"
            @click="s.setMode('workshop-chat')"
          >
            <MessagesSquare
              class="nav-icon"
              :size="navIconSize"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label ws-menu-title"
            >
              <I18nText k="workshop.title" />
              <ChevronDown
                class="ws-expand-chevron"
                :class="{ 'ws-expand-chevron--open': s.workshopExpanded }"
              />
            </span>
          </div>
        </I18nTooltip>
        <transition name="ws-slide">
          <div
            v-if="
              !s.isLearningSpaceStudent &&
              s.workshopExpanded &&
              !s.isCollapsed &&
              s.canAccessWorkshopChat
            "
            class="workshop-panel-host"
          >
            <WorkshopChatHistory />
          </div>
        </transition>

        <!-- Single management tab (e.g. school_admin users-only) -->
        <I18nTooltip
          v-if="!s.isLearningSpaceStudent && s.isManagementPanelUser && s.singleAdminNavTab"
          :k="s.singleAdminNavTab.labelKey"
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <div
            class="nav-item"
            :class="s.navItemClass('admin')"
            @click="s.openDirectAdminTab()"
          >
            <UserPlus
              class="nav-icon"
              :size="navIconSize"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label"
            >
              <I18nText :k="s.singleAdminNavTab.labelKey" />
              <span
                v-if="s.singleAdminNavTab.name === 'showcase' && s.showcasePendingCount > 0"
                class="nav-item-badge"
              >
                {{ s.showcasePendingCount }}
              </span>
            </span>
          </div>
        </I18nTooltip>

        <!-- Management panel (expandable sub-nav) -->
        <I18nTooltip
          v-if="!s.isLearningSpaceStudent && s.isManagementPanelUser && s.showManagementPanelSubnav"
          k="admin.title"
          placement="right"
          :disabled="!s.isCollapsed"
        >
          <div
            class="nav-item"
            :class="s.navItemClass('admin')"
            @click="s.setMode('admin')"
          >
            <Settings
              class="nav-icon"
              :size="navIconSize"
            />
            <span
              v-if="!s.isCollapsed"
              class="nav-label admin-menu-title"
            >
              <I18nText k="admin.title" />
              <span
                v-if="s.showcasePendingCount > 0"
                class="nav-item-badge"
              >
                {{ s.showcasePendingCount }}
              </span>
              <ChevronDown
                class="admin-expand-chevron"
                :class="{ 'admin-expand-chevron--open': s.managementPanelExpanded }"
              />
            </span>
          </div>
        </I18nTooltip>
        <transition name="admin-slide">
          <div
            v-if="
              !s.isLearningSpaceStudent &&
              s.managementPanelExpanded &&
              !s.isCollapsed &&
              s.showManagementPanelSubnav
            "
            class="admin-subnav"
          >
            <template
              v-for="tab in s.adminNavTabs"
              :key="tab.name"
            >
              <template v-if="tab.name === 'feature_dev'">
                <button
                  type="button"
                  class="nav-subitem nav-subitem--parent"
                  :class="s.adminSubItemClass('feature_dev')"
                  @click="s.toggleFeatureDevNav()"
                >
                  <span class="admin-subitem-label"><I18nText :k="tab.labelKey" /></span>
                  <ChevronDown
                    class="admin-expand-chevron admin-expand-chevron--nested"
                    :class="{ 'admin-expand-chevron--open': s.featureDevNavExpanded }"
                  />
                </button>
                <div
                  v-if="s.featureDevNavExpanded"
                  class="admin-subnav-nested"
                >
                  <button
                    v-for="item in s.featureDevNavItems"
                    :key="item.name"
                    type="button"
                    class="nav-subitem nav-subitem--nested"
                    :class="s.featureDevSubItemClass(item.name)"
                    @click="s.navigateFeatureDevSubtab(item.name)"
                  >
                    <span class="admin-subitem-label"><I18nText :k="item.labelKey" /></span>
                  </button>
                </div>
              </template>
              <template v-else-if="tab.name === 'thinking_coins'">
                <button
                  type="button"
                  class="nav-subitem nav-subitem--parent"
                  :class="s.adminSubItemClass('thinking_coins')"
                  @click="s.toggleThinkingCoinNav()"
                >
                  <span class="admin-subitem-label"><I18nText :k="tab.labelKey" /></span>
                  <ChevronDown
                    class="admin-expand-chevron admin-expand-chevron--nested"
                    :class="{ 'admin-expand-chevron--open': s.thinkingCoinNavExpanded }"
                  />
                </button>
                <div
                  v-if="s.thinkingCoinNavExpanded"
                  class="admin-subnav-nested"
                >
                  <button
                    v-for="item in s.thinkingCoinNavItems"
                    :key="item.name"
                    type="button"
                    class="nav-subitem nav-subitem--nested"
                    :class="s.thinkingCoinSubItemClass(item.name)"
                    @click="s.navigateThinkingCoinSubtab(item.name)"
                  >
                    <span class="admin-subitem-label"><I18nText :k="item.labelKey" /></span>
                  </button>
                </div>
              </template>
              <template v-else-if="tab.name === 'settings'">
                <button
                  type="button"
                  class="nav-subitem nav-subitem--parent"
                  :class="s.adminSubItemClass('settings')"
                  @click="s.toggleSettingsNav()"
                >
                  <span class="admin-subitem-label"><I18nText :k="tab.labelKey" /></span>
                  <ChevronDown
                    class="admin-expand-chevron admin-expand-chevron--nested"
                    :class="{ 'admin-expand-chevron--open': s.settingsNavExpanded }"
                  />
                </button>
                <div
                  v-if="s.settingsNavExpanded"
                  class="admin-subnav-nested"
                >
                  <button
                    v-for="item in s.settingsNavItems"
                    :key="item.name"
                    type="button"
                    class="nav-subitem nav-subitem--nested"
                    :class="s.settingsSubItemClass(item.name)"
                    @click="s.navigateSettingsSubtab(item.name)"
                  >
                    <span class="admin-subitem-label"><I18nText :k="item.labelKey" /></span>
                  </button>
                </div>
              </template>
              <button
                v-else
                type="button"
                class="nav-subitem"
                :class="s.adminSubItemClass(tab.name)"
                @click="s.navigateAdminTab(tab.name)"
              >
                <span class="admin-subitem-label"><I18nText :k="tab.labelKey" /></span>
                <span
                  v-if="tab.name === 'showcase' && s.showcasePendingCount > 0"
                  class="admin-subitem-badge"
                >
                  {{ s.showcasePendingCount }}
                </span>
              </button>
            </template>
          </div>
        </transition>
      </div>
      <I18nTooltip
        v-if="s.isCollapsed && s.isAuthenticated"
        k="sidebar.recent.myLibrary"
        placement="right"
      >
        <div
          class="nav-item nav-item--collapsed nav-item--library"
          :class="{ 'is-active': myLibraryOpen }"
          @click="openMyLibrary"
        >
          <FrostedFolderIcon
            class="nav-icon"
            :size="libraryIconSize"
          />
        </div>
      </I18nTooltip>
    </div>
    <SidebarRecentHistory
      v-if="!s.isCollapsed"
      :show-mindmate="showMindmateHistory"
      :show-tasks="showTeachingTasks"
    />
    <CanvasSidebarNewDiagramDialog
      v-if="onCanvasEditor"
      v-model="newDiagramPickerOpen"
    />
  </div>
</template>

<style scoped>
/* Function modules stay fully visible; recent history sits directly below. */
.sidebar-nav-scroll {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-height: 0;
  padding: 8px 12px;
}

.sidebar-nav-main {
  flex: 0 0 auto;
  min-height: auto;
  max-height: none;
  overflow: visible;
  display: flex;
  flex-direction: column;
}

.sidebar-nav-scroll--workshop .sidebar-nav-main {
  flex: 1 1 auto;
  min-height: 0;
  overflow: hidden;
}

.sidebar-nav-scroll--admin .sidebar-nav-main {
  flex: 1 1 auto;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: #d6d3d1 transparent;
}

.sidebar-nav-scroll--admin .sidebar-nav-main::-webkit-scrollbar {
  width: 4px;
}

.sidebar-nav-scroll--admin .sidebar-nav-main::-webkit-scrollbar-track {
  background: transparent;
}

.sidebar-nav-scroll--admin .sidebar-nav-main::-webkit-scrollbar-thumb {
  background-color: #d6d3d1;
  border-radius: 2px;
}

.sidebar-nav-scroll--admin :deep(.sidebar-recent) {
  flex: 0 1 auto;
  min-height: 8.5rem;
  max-height: 36%;
}

.sidebar-nav-mind-section {
  display: flex;
  flex-direction: column;
  flex: 0 0 auto;
  min-height: 0;
  overflow: hidden;
}

.sidebar-nav-mind-section--expanded {
  flex: 1 1 0;
  min-height: 0;
}

.sidebar-nav-rest {
  flex: 0 0 auto;
  overflow: visible;
}

.sidebar-nav-rest--below-history {
  flex: 0 1 auto;
  flex-shrink: 12;
}

.sidebar-nav-scroll--collapsed {
  padding: 8px;
}

.sidebar-nav-scroll--collapsed .sidebar-nav-main {
  flex: 0 0 auto;
  max-height: none;
  overflow: visible;
}

/* Custom nav items (replaces el-menu for inline accordion support) */
button.nav-item {
  appearance: none;
  width: 100%;
  border: none;
  background: transparent;
  font-family: inherit;
  line-height: inherit;
  text-align: start;
}

.nav-item {
  display: flex;
  align-items: center;
  min-height: 40px;
  height: auto;
  padding: 8px 10px;
  border-radius: 10px;
  margin-bottom: 2px;
  font-weight: 500;
  font-size: 14px;
  color: #6b7280;
  cursor: pointer;
  transition:
    background-color 0.15s,
    color 0.15s;
  user-select: none;
  flex-shrink: 0;
}

.nav-item:hover {
  background-color: #f3f4f6;
  color: #111827;
}
.nav-item:hover .nav-icon {
  color: #6b7280;
}
.nav-item.is-active {
  background-color: #f3f4f6;
  color: #111827;
  font-weight: 700;
}
.nav-item.is-active .nav-icon,
.nav-item.is-active:hover .nav-icon {
  color: #111827;
}

.nav-item.is-active .nav-label :deep(.i18n-label__primary),
.nav-subitem.is-active :deep(.i18n-label__primary) {
  font-weight: 700;
}
.nav-item .nav-icon {
  margin-right: 10px;
  flex-shrink: 0;
  color: #9ca3af;
  overflow: visible;
}
.nav-item--collapsed {
  justify-content: center;
  padding: 0;
  height: 42px;
}
.nav-item--collapsed .nav-icon {
  margin-right: 0;
}
.nav-item--library .nav-icon {
  color: inherit;
}

:global(.canvas-history-flyout-popper.el-popper) {
  padding: 10px 8px;
}

.nav-label {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
  min-width: 0;
}

.nav-label :deep(.i18n-label) {
  max-width: 100%;
}

.nav-label :deep(.i18n-label__primary),
.nav-label :deep(.i18n-label__secondary) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nav-divider {
  height: 1px;
  background-color: #e7e5e4;
  margin: 4px 0;
  flex-shrink: 0;
}

/* Inline history panels (accordion) */
.sidebar-panel {
  max-height: 40vh;
  overflow-y: auto;
  overflow-x: hidden;
  flex-shrink: 0;
}

.sidebar-panel.sidebar-panel--fill {
  flex: 1 1 0;
  min-height: 0;
  max-height: none;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.sidebar-panel::-webkit-scrollbar {
  width: 4px;
}
.sidebar-panel::-webkit-scrollbar-track {
  background: transparent;
}
.sidebar-panel::-webkit-scrollbar-thumb {
  background-color: #d6d3d1;
  border-radius: 2px;
}
.sidebar-panel::-webkit-scrollbar-thumb:hover {
  background-color: #a8a29e;
}

.workshop-panel-host {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

/* Panel slide transition (for accordion history panels) */
.panel-slide-enter-active {
  transition:
    max-height 0.3s ease,
    opacity 0.3s ease;
  overflow: hidden;
}
.panel-slide-leave-active {
  transition:
    max-height 0.25s ease,
    opacity 0.25s ease;
  overflow: hidden;
}
.panel-slide-enter-from,
.panel-slide-leave-to {
  max-height: 0;
  opacity: 0;
}
.panel-slide-enter-to,
.panel-slide-leave-from {
  max-height: 100dvh;
  opacity: 1;
}

.nav-item.is-active .admin-expand-chevron {
  color: rgba(255, 255, 255, 0.7);
}

.admin-menu-title {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  flex: 1;
}

.admin-expand-chevron {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
  color: #a8a29e;
  transition: transform 0.2s ease;
  transform: rotate(-90deg);
}

.admin-expand-chevron--open {
  transform: rotate(0deg);
}

.admin-subnav {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-bottom: 4px;
}

.nav-subitem {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: 34px;
  height: auto;
  text-align: left;
  border: none;
  background: transparent;
  border-radius: 8px;
  padding: 4px 12px 4px 36px;
  font-size: 13px;
  font-weight: 500;
  color: #6b7280;
  cursor: pointer;
  transition:
    background-color 0.15s,
    color 0.15s;
}

.nav-subitem:hover {
  background-color: #f5f5f4;
  color: #1c1917;
}

.nav-subitem.is-active {
  background-color: #f3f4f6;
  color: #111827;
  font-weight: 700;
}

.admin-subitem-label {
  flex: 1;
  min-width: 0;
}

.admin-subitem-label :deep(.i18n-label) {
  max-width: 100%;
}

.admin-subitem-label :deep(.i18n-label__primary),
.admin-subitem-label :deep(.i18n-label__secondary) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.admin-subitem-badge {
  margin-left: auto;
  min-width: 1.25rem;
  padding: 0 0.375rem;
  border-radius: 9999px;
  background: #f59e0b;
  color: #fff;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.25rem;
  text-align: center;
}

.nav-item-badge {
  margin-left: 0.375rem;
  min-width: 1.125rem;
  padding: 0 0.35rem;
  border-radius: 9999px;
  background: #f59e0b;
  color: #fff;
  font-size: 10px;
  font-weight: 700;
  line-height: 1.125rem;
  text-align: center;
  vertical-align: middle;
}

.nav-subitem--parent {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.admin-subnav-nested {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-bottom: 2px;
}

.nav-subitem--nested {
  min-height: 36px;
  padding-left: 28px;
  font-size: 13px;
  color: #78716c;
}

.nav-subitem--deep {
  min-height: 34px;
  padding-left: 40px;
  font-size: 12px;
}

.admin-subnav-nested--deep {
  margin-bottom: 0;
}

.admin-expand-chevron--nested {
  width: 12px;
  height: 12px;
}

.admin-slide-enter-active {
  transition: all 0.25s ease;
  overflow: hidden;
}

.admin-slide-leave-active {
  transition: all 0.2s ease;
  overflow: hidden;
}

.admin-slide-enter-from,
.admin-slide-leave-to {
  max-height: 0;
  opacity: 0;
}

.admin-slide-enter-to,
.admin-slide-leave-from {
  max-height: 1200px;
  opacity: 1;
}

/* Workshop chevron indicator */
.ws-menu-title {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  flex: 1;
}

.ws-expand-chevron {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
  color: #a8a29e;
  transition: transform 0.2s ease;
  transform: rotate(-90deg);
}

.ws-expand-chevron--open {
  transform: rotate(0deg);
}
.nav-item.is-active .ws-expand-chevron {
  color: rgba(255, 255, 255, 0.7);
}

/* Workshop panel slide transition */
.ws-slide-enter-active {
  transition: all 0.3s ease;
  overflow: hidden;
}
.ws-slide-leave-active {
  transition: all 0.25s ease;
  overflow: hidden;
}
.ws-slide-enter-from,
.ws-slide-leave-to {
  max-height: 0;
  opacity: 0;
}
.ws-slide-enter-to,
.ws-slide-leave-from {
  max-height: 100vh;
  opacity: 1;
}
</style>
