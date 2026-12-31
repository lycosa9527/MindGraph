import {
  type InjectionKey,
  computed,
  defineAsyncComponent,
  inject,
  provide,
  reactive,
  watch,
} from 'vue'

import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { useAuthStore } from '@/stores'
import { isTeacherOffline } from '@/teacher/runtime'

export const InteractivePageStudio = defineAsyncComponent(
  () => import('./InteractivePageStudio.vue')
)

const studioKey: InjectionKey<ReturnType<typeof createStudio>> = Symbol('CanvasTeachingWorkspace')

function createStudio() {
  const auth = useAuthStore()
  const { showCanvasAiFeatures } = useLearningAiGate()
  const { aiBlockedByCollab } = useCollabGuestAiGate()
  const { featureTeachingWorkspace } = useFeatureFlags()
  const enabled = computed(
    () =>
      !isTeacherOffline() &&
      auth.isAuthenticated &&
      auth.user?.role !== 'student' &&
      showCanvasAiFeatures.value &&
      featureTeachingWorkspace.value
  )
  const session = reactive({
    enabled,
    mode: 'idle' as 'idle' | 'open' | 'hidden',
    generating: false,
  })

  // Drop the private editor if access is revoked or the account changes.
  watch(
    [() => auth.user?.id, enabled, aiBlockedByCollab],
    () => {
      session.mode = 'idle'
      session.generating = false
    },
    { flush: 'sync' }
  )
  return session
}

/** The canvas outlives the ribbon, which unmounts during slide presentation. */
export function provideCanvasStudio() {
  const studio = createStudio()
  provide(studioKey, studio)
  return studio
}

export function useCanvasStudio() {
  const parent = inject(studioKey, null)
  // A standalone training preview has its own diagram provider and no CanvasPage.
  return { studio: parent ?? createStudio(), local: !parent }
}
