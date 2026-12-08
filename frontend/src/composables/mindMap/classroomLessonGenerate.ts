/**
 * Build the classroom page from the confirmation card, then publish it to the preview.
 */
import {
  CLASSROOM_PRESETS,
  type ClassroomInteractionCopy,
  type ClassroomStepId,
  type ClassroomTourStep,
  type InteractionTreeNode,
  type SceneMeasure,
  applyRenderedLook,
  buildTourSteps,
  classroomLessonActivityOrder,
  classroomLessonGenerateError,
  classroomLessonGenerateState,
  classroomLessonGenerationStamp,
  classroomLessonNotes,
  classroomLessonPageHtml,
  classroomLessonPlanMode,
  classroomLessonPreset,
  classroomLessonSubject,
  classroomLessonSubjectCustom,
  countPracticeNodes,
  interactionTreeFromDiagram,
  invalidateClassroomLessonGeneration,
  sceneFromDiagram,
} from '@/composables/mindMap/classroomInteraction'
import {
  type ClassroomLessonBrief,
  type ClassroomLessonTask,
  buildClassroomInteractionHtml,
} from '@/composables/mindMap/classroomInteractionHtml'
import {
  type ClassroomLessonScript,
  requestClassroomLessonScript,
} from '@/composables/mindMap/classroomLessonModel'
import type { Connection, DiagramNode } from '@/types/diagram'

export type ClassroomLessonGenerateResult = 'ready' | 'empty'

function plannedActivities(): ClassroomStepId[] {
  if (classroomLessonPlanMode.value === 'custom') return [...classroomLessonActivityOrder.value]
  const preset = CLASSROOM_PRESETS.find((item) => item.id === classroomLessonPreset.value)
  return preset ? [...preset.activities] : ['guide', 'sheet', 'quiz']
}

function activityTask(
  activity: ClassroomStepId,
  tour: ClassroomLessonTask['steps'],
  labels: ClassroomLessonLabels,
  script: ClassroomLessonScript | null | undefined
): ClassroomLessonTask {
  if (activity === 'sheet') return { id: 'sheet', label: labels.sheet, kind: 'blank', steps: [] }
  if (activity === 'quiz') return { id: 'quiz', label: labels.quiz, kind: 'drag', steps: [] }
  if (activity === 'spark') {
    const lines = (script?.sparks ?? []).map((line) => line.trim()).filter(Boolean)
    const bodies = lines.length > 0 ? lines : [labels.sparkHint]
    return {
      id: 'spark',
      label: labels.spark,
      kind: 'spark',
      steps: bodies.map((body) => ({ title: labels.spark, body, ids: [] })),
    }
  }
  if (activity === 'draw') {
    return {
      id: 'draw',
      label: labels.draw,
      kind: 'draw',
      steps: [{ title: labels.draw, body: script?.drawHint || labels.drawHint, ids: [] }],
    }
  }
  if (activity === 'compare') {
    return {
      id: 'compare',
      label: labels.compare,
      kind: 'compare',
      steps: [{ title: labels.compare, body: labels.compareHint, ids: [] }],
    }
  }
  if (activity === 'refine') {
    return {
      id: 'refine',
      label: labels.refine,
      kind: 'refine',
      steps: [{ title: labels.refine, body: labels.refineHint, ids: [] }],
    }
  }
  return { id: 'guide', label: labels.guide, kind: 'tour', steps: tour }
}

function withScript(
  tree: InteractionTreeNode,
  tour: ClassroomTourStep[],
  script: ClassroomLessonScript | null | undefined
): ClassroomTourStep[] {
  if (!script?.overview) return tour
  return tour.map((step, index) => {
    if (index === 0) return { ...step, body: script.overview }
    const branch = tree.children[index - 1]
    const narration = branch ? script.branches.find((item) => item.id === branch.id)?.narration : ''
    return narration ? { ...step, body: narration } : step
  })
}

export interface ClassroomLessonLabels {
  copy: ClassroomInteractionCopy
  untitled: string
  lessonMark: string
  stage: string
  subject: string
  subjectCustom: string
  lessonKind: string
  guide: string
  sheet: string
  quiz: string
  draw: string
  drawHint: string
  spark: string
  sparkHint: string
  compare: string
  compareHint: string
  refine: string
  refineHint: string
  scoreLabel: string
  levelHigh: string
  levelMid: string
  levelLow: string
  commentOk: string
  commentBad: string
}

export function generateClassroomLessonPage(
  nodes: readonly DiagramNode[],
  connections: readonly Connection[],
  measured: ReadonlyMap<string, SceneMeasure>,
  diagramStyleId: string | undefined,
  flowRoot: ParentNode | null,
  labels: ClassroomLessonLabels,
  script?: ClassroomLessonScript | null
): ClassroomLessonGenerateResult {
  const tree = interactionTreeFromDiagram(nodes, connections)
  if (!tree || countPracticeNodes(tree) === 0) {
    classroomLessonPageHtml.value = ''
    classroomLessonGenerateState.value = 'empty'
    classroomLessonGenerateError.value = ''
    return 'empty'
  }
  const planned = plannedActivities()
  if (planned.length === 0) {
    classroomLessonPageHtml.value = ''
    classroomLessonGenerateState.value = 'needPlan'
    classroomLessonGenerateError.value = ''
    return 'empty'
  }
  const scene = sceneFromDiagram(nodes, connections, measured, diagramStyleId)
  if (flowRoot) applyRenderedLook(scene, flowRoot)
  const tour = withScript(tree, buildTourSteps(tree, labels.copy), script)
  const tasks: ClassroomLessonTask[] = planned.map((activity) =>
    activityTask(activity, tour, labels, script)
  )
  const topic = nodes.find((node) => node.id === 'topic')?.text ?? ''
  const subjectText =
    classroomLessonSubject.value === 'other'
      ? classroomLessonSubjectCustom.value.trim() || labels.subjectCustom
      : labels.subject
  const meta = [labels.stage, subjectText, labels.lessonKind].filter(Boolean).join(' · ')
  const brief: ClassroomLessonBrief = {
    title: `${topic.trim() || labels.untitled}——${labels.lessonMark}`,
    meta,
    tasks,
    notes: script?.note.trim() || classroomLessonNotes.value.trim(),
    feedback: ['instant'],
    scoreLabel: labels.scoreLabel,
    levelHigh: labels.levelHigh,
    levelMid: labels.levelMid,
    levelLow: labels.levelLow,
    commentOk: labels.commentOk,
    commentBad: labels.commentBad,
  }
  const first = tasks[0]
  classroomLessonGenerateError.value = ''
  classroomLessonGenerateState.value = 'ready'
  classroomLessonPageHtml.value = buildClassroomInteractionHtml({
    nodes: scene.nodes,
    edges: scene.edges,
    steps: first?.steps.length ? first.steps : tour,
    start: first?.id ?? 'guide',
    copy: { ...labels.copy, pageTitle: brief.title },
    brief,
  })
  return 'ready'
}

export async function generateClassroomLessonWithModel(
  nodes: readonly DiagramNode[],
  connections: readonly Connection[],
  measured: ReadonlyMap<string, SceneMeasure>,
  diagramStyleId: string | undefined,
  flowRoot: ParentNode | null,
  labels: ClassroomLessonLabels,
  language: string
): Promise<ClassroomLessonGenerateResult> {
  const tree = interactionTreeFromDiagram(nodes, connections)
  const planned = plannedActivities()
  if (!tree || countPracticeNodes(tree) === 0 || planned.length === 0) {
    return generateClassroomLessonPage(
      nodes,
      connections,
      measured,
      diagramStyleId,
      flowRoot,
      labels
    )
  }
  const stamp = invalidateClassroomLessonGeneration()
  classroomLessonGenerateState.value = 'generating'
  classroomLessonGenerateError.value = ''
  const subjectText =
    classroomLessonSubject.value === 'other'
      ? classroomLessonSubjectCustom.value.trim() || labels.subjectCustom
      : labels.subject
  const scene = sceneFromDiagram(nodes, connections, measured, diagramStyleId)
  try {
    const script = await requestClassroomLessonScript({
      language,
      stage: labels.stage,
      subject: subjectText,
      lessonKind: labels.lessonKind,
      notes: classroomLessonNotes.value.trim(),
      title: `${tree.text.trim() || labels.untitled}——${labels.lessonMark}`,
      activities: planned,
      nodes: scene.nodes.map((node) => ({
        id: node.id,
        text: node.text,
        topic: node.topic,
      })),
      edges: scene.edges.map((edge) => ({
        source: edge.source,
        target: edge.target,
      })),
    })
    if (stamp !== classroomLessonGenerationStamp()) return 'empty'
    return generateClassroomLessonPage(
      nodes,
      connections,
      measured,
      diagramStyleId,
      flowRoot,
      labels,
      script
    )
  } catch (error) {
    if (stamp !== classroomLessonGenerationStamp()) return 'empty'
    classroomLessonGenerateState.value = 'failed'
    classroomLessonGenerateError.value = error instanceof Error ? error.message : ''
    return 'empty'
  }
}
