/**
 * While the animation pane is open on a diagram slide, a click on the diagram
 * box selects the whole diagram.
 */
import { shallowRef } from 'vue'

export const diagramBoxPicking = shallowRef(false)
export const diagramBoxSelected = shallowRef(false)
/** Bumps on each click of the diagram box. */
export const diagramBoxPick = shallowRef(0)
