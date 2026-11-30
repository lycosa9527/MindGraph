/**
 * Publish a seminar answer as chunks arrive.
 * The end frame is the saved reply: show it at once when the stream finishes.
 */
import { resolveCollabAssistantEndContent } from '@/utils/mindmateSeminarDisplay'

export function createSeminarTypewriter(options: {
  onPaint: (visible: string) => void
  onDone: () => void
}) {
  let target = ''
  let finished = false

  function paint(): void {
    options.onPaint(target)
  }

  return {
    push(delta: string): void {
      if (!delta) {
        return
      }
      if (finished) {
        target = ''
        finished = false
      }
      target += delta
      paint()
    },
    seal(finalText: string): void {
      if (finished) {
        return
      }
      const next = resolveCollabAssistantEndContent(target, finalText)
      if (next !== target) {
        target = next
        paint()
      }
      finished = true
      options.onDone()
    },
    isActive(): boolean {
      return !finished && target.length > 0
    },
    reset(): void {
      target = ''
      finished = false
    },
  }
}
