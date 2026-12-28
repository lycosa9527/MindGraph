import { effectScope } from 'vue'

import { expect, it, vi } from 'vitest'

import { useCanvasSelectionReset } from '@/composables/canvasPage/useCanvasSelectionReset'
import { eventBus } from '@/composables/core/useEventBus'

const { clearAll, clearSelection } = vi.hoisted(() => ({
  clearAll: vi.fn(),
  clearSelection: vi.fn(),
}))

vi.mock('@/stores', () => ({
  useConceptMapRelationshipStore: () => ({ clearAll }),
  useDiagramStore: () => ({ clearSelection }),
}))

it('clears labels before selection and releases listeners when the canvas closes', () => {
  const scope = effectScope()
  scope.run(useCanvasSelectionReset)
  try {
    eventBus.emit('canvas:pane_clicked', {})
    expect(clearAll).toHaveBeenCalledBefore(clearSelection)
    eventBus.emit('diagram:type_changed', { diagramType: 'concept_map' })
    eventBus.emit('diagram:loaded', { diagramType: 'concept_map' })
    expect(clearAll).toHaveBeenCalledTimes(3)
    expect(clearSelection).toHaveBeenCalledOnce()
  } finally {
    scope.stop()
  }
  eventBus.emit('canvas:pane_clicked', {})
  eventBus.emit('diagram:loaded', { diagramType: 'concept_map' })
  expect(clearAll).toHaveBeenCalledTimes(4)
  expect(clearSelection).toHaveBeenCalledOnce()
})
