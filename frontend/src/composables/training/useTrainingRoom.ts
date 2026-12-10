/**
 * Keep the room in step with the live class, and send one student action.
 */
import { computed, ref, watch } from 'vue'

import { useNotifications } from '@/composables/core/useNotifications'
import { useAuthStore } from '@/stores/auth'
import { useFeatureFlagsStore } from '@/stores/featureFlags'
import { useTrainingStore } from '@/stores/training'
import { shouldSkipTrainingFollow } from '@/utils/trainingClient'

import {
  type RoomKind,
  applyRoomSnapshot,
  ingestLive,
  openRoomSession,
  resetTrainingRoom,
  roomHands,
  roomSessionId,
} from './trainingRoom'
import { TrainingRoomError, fetchTrainingRoom, postTrainingRoom } from './trainingRoomApi'

export function useTrainingRoom() {
  const auth = useAuthStore()
  const flags = useFeatureFlagsStore()
  const training = useTrainingStore()
  const notify = useNotifications()
  const sending = ref(false)
  let loadToken = 0

  const open = computed(() => {
    if (shouldSkipTrainingFollow()) return false
    if (!flags.getFeatureTraining()) return false
    if (!auth.isAuthenticated) return false
    const snap = training.snapshot
    return training.isActive && Boolean(snap.session_id) && snap.org_id != null
  })

  const isHost = computed(() => {
    const mine = Number(auth.user?.id)
    const host = Number(training.snapshot.instructor_id)
    return mine > 0 && host > 0 && mine === host
  })

  const inClass = computed(() => {
    const school = Number(auth.user?.schoolId)
    const org = Number(training.snapshot.org_id)
    return school > 0 && org > 0 && school === org
  })

  const canAct = computed(() => open.value && inClass.value && !isHost.value)
  const canComment = computed(() => open.value && (inClass.value || isHost.value))
  const myHandUp = computed(() => {
    const mine = Number(auth.user?.id)
    return mine > 0 && roomHands.value.some((row) => row.user_id === mine)
  })

  async function syncRoom(key: string): Promise<void> {
    const token = ++loadToken
    if (!key) {
      resetTrainingRoom()
      return
    }
    const splitAt = key.indexOf(':')
    const orgId = Number(key.slice(0, splitAt))
    const sessionId = key.slice(splitAt + 1)
    if (!sessionId || !Number.isInteger(orgId) || orgId <= 0) {
      resetTrainingRoom()
      return
    }
    openRoomSession(sessionId)
    let snap: Awaited<ReturnType<typeof fetchTrainingRoom>> | null
    try {
      snap = await fetchTrainingRoom(orgId, sessionId)
    } catch {
      await new Promise((resolve) => window.setTimeout(resolve, 400))
      if (token !== loadToken || roomSessionId.value !== sessionId) return
      try {
        snap = await fetchTrainingRoom(orgId, sessionId)
      } catch {
        snap = null
      }
    }
    if (token !== loadToken || roomSessionId.value !== sessionId) return
    applyRoomSnapshot(sessionId, snap?.messages ?? [], snap?.hands ?? [])
  }

  watch(
    () => {
      if (!open.value) return ''
      return `${training.snapshot.org_id}:${training.snapshot.session_id}`
    },
    (key) => {
      void syncRoom(key)
    },
    { immediate: true }
  )

  async function send(kind: RoomKind, text = ''): Promise<boolean> {
    if (sending.value) return false
    const orgId = training.snapshot.org_id
    const sessionId = training.snapshot.session_id
    if (orgId == null || !sessionId) return false
    if ((kind === 'question' || kind === 'comment' || kind === 'danmu') && !text.trim()) {
      return false
    }
    sending.value = true
    try {
      const message = await postTrainingRoom(orgId, sessionId, { kind, text })
      if (message) ingestLive(message, sessionId)
      return true
    } catch (err) {
      if (err instanceof TrainingRoomError && err.status === 429) {
        notify.errorKey('training.room.rate')
      } else {
        notify.errorKey('training.room.failed')
      }
      return false
    } finally {
      sending.value = false
    }
  }

  return { open, canAct, canComment, myHandUp, sending, send }
}
