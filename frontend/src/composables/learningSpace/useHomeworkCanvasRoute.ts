/**
 * Keep Learning Space homework session in sync with canvas route query.
 * Desktop `/canvas` and mobile `/m/canvas` share this path.
 */
import { watch } from 'vue'
import { useRoute } from 'vue-router'

import { planHomeworkRouteSync } from '@/composables/learningSpace/homeworkCanvasRoutePlan'
import { useLearningAssignmentCanvasStore } from '@/stores/learningAssignmentCanvas'

export {
  parseHomeworkAssignmentId,
  planHomeworkRouteSync,
  type HomeworkRoutePlan,
} from '@/composables/learningSpace/homeworkCanvasRoutePlan'

/** Watch canvas `assignmentId` and keep the homework store aligned. */
export function useHomeworkCanvasRoute(): void {
  const route = useRoute()
  const homework = useLearningAssignmentCanvasStore()

  async function syncFromRoute(): Promise<void> {
    const plan = planHomeworkRouteSync(
      { assignmentId: route.query.assignmentId },
      route.path,
      homework.isActive
    )
    if (plan.action === 'activate') {
      homework.setReturnPath(plan.returnPath)
      await homework.activate(plan.assignmentId)
      return
    }
    if (plan.action === 'clear') {
      homework.clear()
    }
  }

  watch(
    () => route.query.assignmentId,
    () => {
      void syncFromRoute()
    },
    { immediate: true }
  )
}
