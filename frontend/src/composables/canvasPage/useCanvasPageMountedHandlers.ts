/**
 * useCanvasPageMountedHandlers
 *
 * Registers CanvasPage ``eventBus.onWithOwner`` blocks:
 *   - node_editor:tab_pressed → concept-map focus and root-concept review
 *   - diagramBrainstorm:opened  → AI brainstorm session start
 * History capture lives in ``useDiagramSnapshotCapture`` (desktop and mobile).
 *
 * All listeners are registered under the ``'CanvasPage'`` owner so they are
 * torn down by ``eventBus.removeAllListenersForOwner('CanvasPage')`` in
 * ``onUnmounted``.
 */
import { type ComputedRef, nextTick, onMounted } from 'vue'

import { useNotifications, useSnapshotHistory } from '@/composables'
import { useDiagramSnapshotCapture } from '@/composables/canvasPage/useDiagramSnapshotCapture'
import { eventBus } from '@/composables/core/useEventBus'
import { useAuthStore, useDiagramStore } from '@/stores'
import { useConceptMapFocusReviewStore } from '@/stores/conceptMapFocusReview'
import { useConceptMapRootConceptReviewStore } from '@/stores/conceptMapRootConceptReview'
import { getTopicRootConceptTargetId } from '@/utils/conceptMapTopicRootEdge'

export function useCanvasPageMountedHandlers(options: {
  snapshotHistory: ReturnType<typeof useSnapshotHistory>
  startDiagramBrainstormSession: (opts: { keepSessionId: boolean }) => void
  isDiagramOwner?: ComputedRef<boolean>
}) {
  const { snapshotHistory, startDiagramBrainstormSession, isDiagramOwner } = options

  useDiagramSnapshotCapture({ snapshotHistory, isDiagramOwner })

  const diagramStore = useDiagramStore()
  const authStore = useAuthStore()
  const focusReviewStore = useConceptMapFocusReviewStore()
  const rootConceptReviewStore = useConceptMapRootConceptReviewStore()
  const notify = useNotifications()

  onMounted(() => {
    // ── node_editor:tab_pressed ──────────────────────────────────────────
    eventBus.onWithOwner(
      'node_editor:tab_pressed',
      (data: { nodeId?: string; draftText?: string }) => {
        const nodeId = data?.nodeId
        if (!nodeId) return

        const dt = diagramStore.type
        if (dt === 'mindmap' || dt === 'mind_map') return

        if (diagramStore.type === 'concept_map' && nodeId === 'topic') {
          const draft = typeof data.draftText === 'string' ? data.draftText.trim() : ''
          if (draft) {
            eventBus.emit('node:text_updated', { nodeId: 'topic', text: draft })
          }
          void focusReviewStore.runFocusReviewManual()
          return
        }

        if (diagramStore.type === 'concept_map') {
          const rootTid = getTopicRootConceptTargetId(diagramStore.data?.connections)
          if (rootTid && nodeId === rootTid) {
            const draft = typeof data.draftText === 'string' ? data.draftText.trim() : ''
            if (draft) {
              eventBus.emit('node:text_updated', { nodeId: rootTid, text: draft })
            }
            if (!authStore.isAuthenticated) {
              notify.warningKey('notification.signInToUse')
              return
            }
            void rootConceptReviewStore.runRootConceptManual()
          }
        }
      },
      'CanvasPage'
    )

    // ── diagramBrainstorm:opened ───────────────────────────────────────────────
    eventBus.onWithOwner(
      'diagramBrainstorm:opened',
      (data: { hasRestoredSession?: boolean; wasPanelAlreadyOpen?: boolean }) => {
        if (diagramStore.type === 'concept_map') return
        if (!data.hasRestoredSession && diagramStore.data?.nodes?.length) {
          nextTick().then(() =>
            startDiagramBrainstormSession({ keepSessionId: data.wasPanelAlreadyOpen ?? false })
          )
        }
      },
      'CanvasPage'
    )
  })
}

export type CanvasPageMountedHandlersOptions = Parameters<typeof useCanvasPageMountedHandlers>[0]
