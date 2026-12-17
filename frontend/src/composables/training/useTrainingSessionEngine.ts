/**
 * Binds training:* bus commands to the Pinia session store.
 */
import { onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  applyTrainingNavigate,
  trainingSteerMode,
} from '@/composables/training/applyTrainingSnapshot'
import { applyTrainingUiTarget } from '@/composables/training/applyTrainingUiTarget'
import { requestTrainingStep } from '@/composables/training/trainingCommands'
import { watchHostActivityAdvance } from '@/composables/training/trainingHostAdvance'
import { applyTrainingUiLock } from '@/composables/training/trainingUiLock'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import '@/styles/training-stop-confirm.css'
import { shouldHoldTrainingHostOnMobile } from '@/utils/trainingClient'

const OWNER = 'TrainingSessionEngine'

export function useTrainingSessionEngine(): void {
  const { t } = useLanguage()
  const notify = useNotifications()
  const authStore = useAuthStore()
  const training = useTrainingStore()
  const router = useRouter()
  const route = useRoute()
  let stopConfirmOpen = false

  watchHostActivityAdvance({
    active: () =>
      training.snapshot.state === 'live' &&
      training.snapshot.instructor_id != null &&
      training.snapshot.instructor_id === myUserId(),
    step: () => training.snapshot.step,
    orgId: () => training.snapshot.org_id ?? null,
    studentIds: () =>
      training.rosterRows.map((row) => row.user_id).filter((id) => id !== myUserId()),
    loadRoster: () => {
      void training.fetchRoster()
    },
    advance: () => {
      if (training.busy) return
      requestTrainingStep(1)
    },
  })

  function myUserId(): number {
    return Number(authStore.user?.id)
  }

  function isForeignSession(): boolean {
    return (
      training.isActive &&
      training.snapshot.instructor_id != null &&
      training.snapshot.instructor_id !== myUserId()
    )
  }

  function hostName(): string {
    return (training.snapshot.instructor_name || '').trim() || '—'
  }

  async function followStage(): Promise<void> {
    const snap = training.snapshot
    if (!snap.course_id || (!snap.step && !snap.diagram_type)) return
    if (
      shouldHoldTrainingHostOnMobile(
        route.path,
        snap.instructor_id,
        Number(authStore.user?.id) || null
      )
    ) {
      training.markApplied(snap.seq)
      return
    }
    const moved = await applyTrainingNavigate(router, route.path, snap)
    const step = snap.step
    if (moved || step?.modal_key || step?.focus_key) {
      await applyTrainingUiTarget({
        modalKey: step?.modal_key,
        focusKey: step?.focus_key,
      })
    } else {
      applyTrainingUiLock(null)
    }
    training.markApplied(snap.seq)
  }

  async function steer(work: () => Promise<void>): Promise<void> {
    try {
      await work()
    } catch {
      notify.errorKey('training.steerFailed')
    }
  }

  async function steerThenFollow(work: () => Promise<void>): Promise<void> {
    await steer(async () => {
      await work()
      await followStage()
    })
  }

  async function announceRoomReady(): Promise<void> {
    await training.refreshReady()
    notify.successKey('training.moduleReady')
  }

  async function onStart(): Promise<void> {
    if (training.isActive && !isForeignSession()) {
      await announceRoomReady()
      return
    }
    const code = await training.startSession()
    if (code === 'ok') {
      await announceRoomReady()
      return
    }
    if (code === 'pick_org') {
      notify.warningKey('training.pickOrgFirst')
      return
    }
    if (code === 'instructor_busy') {
      notify.warningKey('training.hostedElsewhere')
      return
    }
    if (code === 'confirm_mismatch') {
      notify.warningKey('training.confirmMismatch')
      return
    }
    if (code === 'org_busy') {
      if (training.isActive && !isForeignSession()) {
        await announceRoomReady()
        return
      }
      notify.warningKey('training.takeoverHint', { name: hostName() })
      return
    }
    notify.errorKey('training.startFailed')
  }

  async function onPlay(courseId: string): Promise<void> {
    if (training.selectedOrgId == null) {
      notify.warningKey('training.pickOrgFirst')
      return
    }
    if (isForeignSession()) {
      notify.warningKey('training.takeoverHint', { name: hostName() })
      return
    }
    if (!training.isActive) {
      notify.warningKey('training.startFirst')
      return
    }
    await steerThenFollow(() => training.playCourse(courseId))
  }

  eventBus.onWithOwner(
    'training:start_requested',
    () => {
      void onStart()
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:play_requested',
    (payload) => {
      void onPlay(payload.courseId)
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:pause_requested',
    () => {
      if (training.busy) return
      void steer(() => training.pauseSession())
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:resume_requested',
    () => {
      if (training.busy) return
      void steerThenFollow(() => training.resumeSession())
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:end_requested',
    (payload) => {
      if (stopConfirmOpen || training.busy) return
      if (payload?.confirmed) {
        void steer(() => training.endSession())
        return
      }
      stopConfirmOpen = true
      void swissGlassConfirm(t('training.confirmStop'), t('training.stop'), {
        type: 'warning',
      })
        .then(() => steer(() => training.endSession()))
        .catch(() => undefined)
        .finally(() => {
          stopConfirmOpen = false
        })
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:takeover_requested',
    () => {
      if (training.busy) return
      void steerThenFollow(() => training.takeoverSession())
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:step_requested',
    (payload) => {
      void steerThenFollow(() => training.stepSession(payload.delta))
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:free_requested',
    (payload) => {
      const currentlyFree = trainingSteerMode(training.snapshot) === 'free'
      const next = payload.free ?? !currentlyFree
      if (next && currentlyFree) return
      if (next) {
        void steer(() => training.freeSession(true))
        return
      }
      void steerThenFollow(() => training.freeSession(false))
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:select_org_requested',
    (payload) => {
      void training.selectOrg(payload.orgId).then((code) => {
        if (code === 'locked') notify.warningKey('training.hostedElsewhere')
      })
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:search_orgs_requested',
    (payload) => {
      void training.loadOrgs(payload.query)
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:chip_selected',
    (payload) => {
      training.setPendingChip(payload.option)
    },
    OWNER
  )
  eventBus.onWithOwner(
    'training:roster_invalidate',
    () => {
      if (!authStore.isPlatformLevel || !training.isActive) return
      void training.fetchRoster()
    },
    OWNER
  )

  onUnmounted(() => {
    eventBus.removeAllListenersForOwner(OWNER)
  })
}
