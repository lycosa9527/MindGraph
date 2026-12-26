import type { RouterHistory } from 'vue-router'

/** Only an explicit lesson selection requests playback, not a shared URL or a reload. */
export function lessonLocation(id: string, courseId?: string) {
  return {
    path: `/certification/courses/${encodeURIComponent(id)}`,
    state: { playLesson: id, courseId: courseId ?? null },
  }
}

export function consumeLessonAutoplay(history: RouterHistory, id: string): boolean {
  if (history.state.playLesson !== id) return false
  history.replace(history.location, { ...history.state, playLesson: null })
  return true
}
