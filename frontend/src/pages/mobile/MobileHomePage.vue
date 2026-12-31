<script setup lang="ts">
/**
 * MobileHomePage — Landing page for mobile.
 * MindGraph first (图示), then MindMate, teaching workspace, learning space, Kitty,
 * Voice notes, organization management (create-org roles), account.
 * Flex scroll uses min-h-0 so cards stay reachable.
 */
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'

import {
  Building2,
  ChevronRight,
  ClipboardList,
  GraduationCap,
  MessageSquare,
  Mic,
  PanelsTopLeft,
  UserCog,
  Workflow,
} from '@lucide/vue'

import { useTrainingRemoteSync } from '@/composables/training/useTrainingRemoteSync'
import { useAuthStore, useFeatureFlagsStore } from '@/stores'
import { useTrainingStore } from '@/stores/training'
import { canSeeMobileOrgManagement } from '@/utils/adminCapabilities'

const router = useRouter()
const authStore = useAuthStore()
const featureFlagsStore = useFeatureFlagsStore()
const training = useTrainingStore()

const displayName = computed(() => authStore.user?.username || '')

const showLearningSpaceCard = computed(
  () =>
    authStore.user?.role === 'student' ||
    Boolean(featureFlagsStore.flags?.feature_student_learning_space)
)
const isLearningSpaceStudent = computed(() => authStore.user?.role === 'student')
const showTrainingCard = computed(
  () => Boolean(featureFlagsStore.flags?.feature_training) && authStore.isPlatformLevel
)
const trainingLive = computed(() => {
  const mine = Number(authStore.user?.id)
  return (
    showTrainingCard.value &&
    training.isActive &&
    mine > 0 &&
    Number(training.snapshot.instructor_id) === mine
  )
})

const showOrgsCard = computed(() =>
  canSeeMobileOrgManagement(authStore.adminCapabilitiesPayload, authStore.adminCapabilitiesLoaded)
)

useTrainingRemoteSync()

onMounted(() => {
  void featureFlagsStore.fetchFlags()
  void authStore.loadAdminCapabilities()
})

function goToMindMate() {
  router.push('/m/mindmate')
}

function goToMindGraph() {
  router.push('/m/mindgraph')
}

function goToKitty() {
  router.push('/m/kitty')
}

function goToAccount() {
  router.push('/m/account')
}

function goToOrgs() {
  router.push('/m/orgs')
}

function goToVoiceNotes() {
  router.push('/m/voice-notes')
}

function goToTraining() {
  router.push('/m/training')
}

function goToLearningSpace() {
  router.push('/m/learning-space')
}
</script>

<template>
  <div class="mobile-home flex-1 min-h-0 overflow-y-auto overflow-x-hidden">
    <div class="px-4 pt-4 pb-8 max-w-md mx-auto space-y-3">
      <!-- Welcome -->
      <div class="text-center mb-4">
        <div
          class="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-indigo-600 text-white text-xl font-bold mb-2"
        >
          M
        </div>
        <h2 class="text-lg font-bold text-gray-900">
          <I18nText k="app.brandName" />
        </h2>
        <p class="text-xs text-gray-500 mt-1 px-1">
          <I18nText k="mindmate.welcomeSubtitle" />
        </p>
      </div>

      <!-- MindGraph first: diagram / 图示 entry -->
      <button
        class="feature-card w-full flex items-center gap-4 p-5 bg-white rounded-2xl border border-gray-200 active:bg-gray-50 transition-colors text-left"
        @click="goToMindGraph"
      >
        <div
          class="flex items-center justify-center w-12 h-12 rounded-xl bg-purple-50 text-purple-600 shrink-0"
        >
          <Workflow :size="24" />
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-base font-semibold text-gray-900">MindGraph</div>
          <div class="text-sm text-gray-500 mt-0.5">
            <I18nText k="mobile.mindgraphDesc" />
          </div>
        </div>
        <ChevronRight
          :size="20"
          class="text-gray-400 shrink-0"
        />
      </button>

      <button
        v-if="!isLearningSpaceStudent"
        class="feature-card w-full flex items-center gap-4 p-5 bg-white rounded-2xl border border-gray-200 active:bg-gray-50 transition-colors text-left"
        @click="goToMindMate"
      >
        <div
          class="flex items-center justify-center w-12 h-12 rounded-xl bg-blue-50 text-blue-600 shrink-0"
        >
          <MessageSquare :size="24" />
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-base font-semibold text-gray-900">MindMate</div>
          <div class="text-sm text-gray-500 mt-0.5">
            <I18nText k="mobile.mindmateDesc" />
          </div>
        </div>
        <ChevronRight
          :size="20"
          class="text-gray-400 shrink-0"
        />
      </button>

      <button
        v-if="
          authStore.isAuthenticated &&
          !isLearningSpaceStudent &&
          featureFlagsStore.flags?.feature_teaching_workspace
        "
        class="feature-card w-full flex items-center gap-4 p-5 bg-white rounded-2xl border border-gray-200 active:bg-gray-50 transition-colors text-left"
        @click="router.push('/m/teaching-workspace')"
      >
        <div
          class="flex items-center justify-center w-12 h-12 rounded-xl bg-indigo-50 text-indigo-600 shrink-0"
        >
          <PanelsTopLeft :size="24" />
        </div>
        <div class="flex-1 min-w-0 text-base font-semibold text-gray-900">
          <I18nText k="canvas.web.workspace" />
        </div>
        <ChevronRight
          :size="20"
          class="text-gray-400 shrink-0"
        />
      </button>

      <button
        v-if="showLearningSpaceCard"
        class="feature-card w-full flex items-center gap-4 p-5 bg-white rounded-2xl border border-gray-200 active:bg-gray-50 transition-colors text-left"
        @click="goToLearningSpace"
      >
        <div
          class="flex items-center justify-center w-12 h-12 rounded-xl bg-sky-50 text-sky-700 shrink-0"
        >
          <ClipboardList :size="24" />
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-base font-semibold text-gray-900">
            <I18nText k="sidebar.learningSpace" />
          </div>
          <div class="text-sm text-gray-500 mt-0.5">
            <I18nText k="learningSpace.mobileCardHint" />
          </div>
        </div>
        <ChevronRight
          :size="20"
          class="text-gray-400 shrink-0"
        />
      </button>

      <!-- Kitty -->
      <button
        v-if="!isLearningSpaceStudent"
        class="feature-card w-full flex items-center gap-4 p-5 bg-white rounded-2xl border border-gray-200 active:bg-gray-50 transition-colors text-left"
        @click="goToKitty"
      >
        <div
          class="flex items-center justify-center w-12 h-12 rounded-xl bg-violet-50 shrink-0 text-[1.65rem] leading-none"
          aria-hidden="true"
        >
          <span class="select-none">😺</span>
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-base font-semibold text-gray-900">
            <I18nText k="mobile.kittyCardTitle" />
          </div>
          <div class="text-sm text-gray-500 mt-0.5">
            <I18nText k="mobile.kittyCardDesc" />
          </div>
        </div>
        <ChevronRight
          :size="20"
          class="text-gray-400 shrink-0"
        />
      </button>

      <button
        v-if="showTrainingCard"
        class="feature-card w-full flex items-center gap-4 p-5 bg-white rounded-2xl border border-gray-200 active:bg-gray-50 transition-colors text-left"
        @click="goToTraining"
      >
        <div
          class="flex items-center justify-center w-12 h-12 rounded-xl bg-teal-50 text-teal-700 shrink-0"
        >
          <GraduationCap :size="24" />
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-base font-semibold text-gray-900">
            <I18nText k="training.title" />
            <span
              v-if="trainingLive"
              class="training-live"
              ><I18nText k="training.remoteLive"
            /></span>
          </div>
          <div class="text-sm text-gray-500 mt-0.5">
            <I18nText k="training.remoteCardHint" />
          </div>
        </div>
        <ChevronRight
          :size="20"
          class="text-gray-400 shrink-0"
        />
      </button>

      <button
        v-if="!isLearningSpaceStudent"
        class="feature-card w-full flex items-center gap-4 p-5 bg-white rounded-2xl border border-gray-200 active:bg-gray-50 transition-colors text-left"
        @click="goToVoiceNotes"
      >
        <div
          class="flex items-center justify-center w-12 h-12 rounded-xl bg-rose-50 text-rose-600 shrink-0"
        >
          <Mic :size="24" />
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-base font-semibold text-gray-900">
            <I18nText k="landing.diagramGrid.voice_notes.title" />
          </div>
          <div class="text-sm text-gray-500 mt-0.5">
            <I18nText k="landing.diagramGrid.voice_notes.desc" />
          </div>
        </div>
        <ChevronRight
          :size="20"
          class="text-gray-400 shrink-0"
        />
      </button>

      <!-- Organization management (superadmin / expert / teaching researcher) -->
      <button
        v-if="showOrgsCard"
        class="feature-card w-full flex items-center gap-4 p-5 bg-white rounded-2xl border border-gray-200 active:bg-gray-50 transition-colors text-left"
        @click="goToOrgs"
      >
        <div
          class="flex items-center justify-center w-12 h-12 rounded-xl bg-amber-50 text-amber-600 shrink-0"
        >
          <Building2 :size="24" />
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-base font-semibold text-gray-900">
            <I18nText k="mobile.orgsCardTitle" />
          </div>
          <div class="text-sm text-gray-500 mt-0.5">
            <I18nText k="mobile.orgsCardDesc" />
          </div>
        </div>
        <ChevronRight
          :size="20"
          class="text-gray-400 shrink-0"
        />
      </button>

      <!-- Account Card -->
      <button
        class="feature-card w-full flex items-center gap-4 p-5 bg-white rounded-2xl border border-gray-200 active:bg-gray-50 transition-colors text-left"
        @click="goToAccount"
      >
        <div
          class="flex items-center justify-center w-12 h-12 rounded-xl bg-green-50 text-green-600 shrink-0"
        >
          <UserCog :size="24" />
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-base font-semibold text-gray-900 truncate">
            {{ displayName }}
          </div>
          <div class="text-sm text-gray-500 mt-0.5 truncate">
            <I18nText k="mobile.accountDesc" />
          </div>
        </div>
        <ChevronRight
          :size="20"
          class="text-gray-400 shrink-0"
        />
      </button>

      <!-- Footer -->
      <div class="text-center text-xs text-gray-400 pt-4">
        &copy; {{ new Date().getFullYear() }} MindSpring AI
      </div>
    </div>
  </div>
</template>

<style scoped>
.feature-card {
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}

.feature-card:active {
  transform: scale(0.99);
}

.mobile-home {
  padding-bottom: env(safe-area-inset-bottom);
}
.training-live {
  margin-left: 0.4rem;
  color: #0f766e;
  font-size: 0.7rem;
  font-weight: 650;
  letter-spacing: 0.04em;
  vertical-align: middle;
}
</style>
