import { onScopeDispose } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useConceptMapRelationshipStore, useDiagramStore } from '@/stores'

/** Dismiss relationship suggestions on both desktop pane clicks and mobile taps. */
export function useCanvasSelectionReset(): void {
  const diagram = useDiagramStore()
  const relationships = useConceptMapRelationshipStore()
  const clearLabels = () => relationships.clearAll()
  const offPane = eventBus.on('canvas:pane_clicked', () => {
    clearLabels()
    diagram.clearSelection()
  })
  const offType = eventBus.on('diagram:type_changed', clearLabels)
  const offLoad = eventBus.on('diagram:loaded', clearLabels)

  onScopeDispose(() => {
    offPane()
    offType()
    offLoad()
    clearLabels()
  })
}
