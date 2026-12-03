/** Builder dialogs opened from the ribbon bar and mounted by the editor page. */
import { ref } from 'vue'

export const builderFindOpen = ref(false)
export const builderExportOpen = ref(false)
/** Ribbon 格式刷: bumped to arm the painter; the editor reports what it can paint. */
export const builderPainterArm = ref(0)
export const builderPainting = ref(false)
export const builderCanPaint = ref(false)
/** While true the stage drops editing chrome so captures look like the presented slide. */
export const builderExporting = ref(false)
