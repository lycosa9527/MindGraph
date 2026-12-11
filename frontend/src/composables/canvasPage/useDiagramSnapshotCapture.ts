/**
 * Turns ``snapshot:requested`` into a stored history version.
 * Desktop and mobile both register this so an explicit save can record one.
 */
import { type ComputedRef, onMounted, onUnmounted } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { canMutateDiagramSnapshots } from '@/composables/editor/diagramSnapshotVersions'
import type { useSnapshotHistory } from '@/composables/editor/useSnapshotHistory'
import { SAVE } from '@/config'
import { useDiagramStore } from '@/stores'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { getDiagramPersistBaseSpec } from '@/utils/diagramPersistBaseSpec'

const SNAPSHOT_CAPTURE_OWNER = 'DiagramSnapshotCapture'

export function useDiagramSnapshotCapture(options: {
  snapshotHistory: ReturnType<typeof useSnapshotHistory>
  isDiagramOwner?: ComputedRef<boolean>
}): void {
  const { snapshotHistory, isDiagramOwner } = options
  const diagramStore = useDiagramStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const notify = useNotifications()
  const { t } = useLanguage()

  onMounted(() => {
    eventBus.onWithOwner(
      'snapshot:requested',
      async (data) => {
        if (
          !canMutateDiagramSnapshots({
            collabSessionActive: diagramStore.collabSessionActive,
            isDiagramOwner: isDiagramOwner?.value,
          })
        ) {
          return
        }
        const diagramId = savedDiagramsStore.activeDiagramId
        if (!diagramId) return
        const spec = getDiagramPersistBaseSpec()
        if (!spec) return
        const result = await snapshotHistory.takeSnapshot(diagramId, spec)
        if (!result) return
        if (result.ok) {
          if (!data.silent) {
            notify.successKey('canvas.toolbar.snapshotTaken', { n: result.snapshot.version_number })
          }
          return
        }
        const { status, message } = result
        if (status === 413) {
          notify.errorKey('canvas.toolbar.snapshotTooLarge', { max: SAVE.MAX_SPEC_SIZE_KB })
          return
        }
        if (status === 429) {
          notify.errorKey('canvas.toolbar.snapshotRateLimited')
          return
        }
        if (status === 404) {
          notify.errorKey('canvas.toolbar.snapshotDiagramNotFound')
          return
        }
        if (status === 409) {
          const hint = message.toLowerCase()
          if (hint.includes('save the diagram') || hint.includes('saved to the database')) {
            notify.errorKey('canvas.toolbar.snapshotSaveFirst')
          } else {
            notify.error(message || t('canvas.toolbar.snapshotConflict'))
          }
          return
        }
        if (message) {
          notify.error(message)
          return
        }
        notify.errorKey('canvas.toolbar.snapshotFailed')
      },
      SNAPSHOT_CAPTURE_OWNER
    )
  })

  onUnmounted(() => {
    eventBus.removeAllListenersForOwner(SNAPSHOT_CAPTURE_OWNER)
  })
}
