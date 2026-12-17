import type { CanvasInputMode } from '@/config/canvasInputMode'

/** Branch controls stay at 1x on every canvas, including tablet / board. */
export function mindMapControlScale(_mode: CanvasInputMode): number {
  return 1
}
