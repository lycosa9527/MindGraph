/**
 * Classroom-interaction studio: split the canvas and preview a standalone HTML page.
 */
import { ref } from 'vue'

import type { Connection, DiagramNode } from '@/types/diagram'
import { isMindMapTreeConnection } from '@/utils/mindMapLocation'

import { mindMapPreviewEdges } from './classroomInteractionEdges'

export type ClassroomInteractionMode = 'slides' | 'blanks' | 'drag'

export interface InteractionTreeNode {
  id: string
  text: string
  children: InteractionTreeNode[]
}

export interface ClassroomInteractionCopy {
  pageTitle: string
  slides: string
  blanks: string
  drag: string
  overview: string
  prev: string
  next: string
  check: string
  reveal: string
  reset: string
  correct: string
  tryAgain: string
  dropHint: string
  typeHint: string
  needBranches: string
  voiceOn: string
  voiceOff: string
  replay: string
  centerLead: string
  branchLead: string
}

export interface ClassroomSceneNode {
  id: string
  text: string
  x: number
  y: number
  w: number
  h: number
  fill: string
  border: string
  color: string
  radius: number
  topic: boolean
  fontSize: number
  fontWeight: string
  fontFamily: string
  borderWidth: number
  padding: string
  shadow: string
}

export interface ClassroomSceneEdge {
  source: string
  target: string
  sourceSide: 'left' | 'right' | 'top' | 'bottom'
  targetSide: 'left' | 'right' | 'top' | 'bottom'
  color: string
  /** SVG path in the same coordinates as the nodes. Empty means a fallback curve. */
  d: string
  width: number
  opacity: number
  linecap: 'butt' | 'round'
  /** Nodes this stroke belongs to. Used to dim it with the current step. */
  ids: string[]
}

export interface ClassroomTourStep {
  title: string
  body: string
  ids: string[]
}

export const classroomInteractionOpen = ref(false)
export const classroomInteractionMode = ref<ClassroomInteractionMode>('slides')

/** Lesson brief on the left of the classroom studio. Session-only. */
export const classroomLessonStage = ref('')
export const classroomLessonSubject = ref('')
export const classroomLessonSubjectCustom = ref('')
export const classroomLessonKind = ref('')
/** Free-text extra requirements from the confirmation card. */
export const classroomLessonNotes = ref('')

export const CLASSROOM_ACTIVITIES = ['guide', 'sheet', 'quiz', 'draw'] as const
export type ClassroomActivityId = (typeof CLASSROOM_ACTIVITIES)[number]

/** Steps that appear in a finished sequence and not in the free-combination library. */
export type ClassroomStepId = ClassroomActivityId | 'spark' | 'compare' | 'refine'

/** Finished sequences. Free combination reorders the library activities. */
export const CLASSROOM_PRESETS = [
  { id: 'scaffold-ladder', activities: ['guide', 'sheet', 'quiz'] },
  { id: 'read-then-quiz', activities: ['spark', 'draw'] },
  { id: 'sheet-first', activities: ['draw', 'compare', 'refine'] },
] as const satisfies readonly { id: string; activities: readonly ClassroomStepId[] }[]

export const classroomLessonPlanMode = ref<'preset' | 'custom'>('preset')
export const classroomLessonPreset =
  ref<(typeof CLASSROOM_PRESETS)[number]['id']>('scaffold-ladder')
export const classroomLessonActivityOrder = ref<ClassroomActivityId[]>(['guide', 'sheet', 'quiz'])

/** Filled only after「生成课堂交互网页」. */
export const classroomLessonPageHtml = ref('')
export const classroomLessonGenerateState = ref<
  'idle' | 'empty' | 'needPlan' | 'generating' | 'ready' | 'failed'
>('idle')
export const classroomLessonGenerateError = ref('')
let classroomLessonGeneration = 0

/** Bump so an in-flight model request cannot publish after the teacher leaves. */
export function invalidateClassroomLessonGeneration(): number {
  classroomLessonGeneration += 1
  return classroomLessonGeneration
}

export function classroomLessonGenerationStamp(): number {
  return classroomLessonGeneration
}

export function classroomLessonTitle(topic: string, untitled: string, mark: string): string {
  const name = topic.trim() || untitled
  return `${name}——${mark}`
}

export function toggleClassroomInteraction(): void {
  classroomInteractionOpen.value = !classroomInteractionOpen.value
}

export function closeClassroomInteraction(): void {
  invalidateClassroomLessonGeneration()
  classroomInteractionOpen.value = false
  classroomLessonPageHtml.value = ''
  classroomLessonGenerateState.value = 'idle'
  classroomLessonGenerateError.value = ''
}

function nodeLabel(node: DiagramNode): string {
  const data = node.data as { hidden?: boolean; hiddenAnswer?: string } | undefined
  if (data?.hidden && typeof data.hiddenAnswer === 'string' && data.hiddenAnswer.trim()) {
    return data.hiddenAnswer.trim()
  }
  return (node.text ?? '').trim()
}

function prune(node: InteractionTreeNode): InteractionTreeNode | null {
  const children = node.children
    .map((child) => prune(child))
    .filter((child): child is InteractionTreeNode => child !== null)
  if (!node.text && children.length === 0) return null
  return { id: node.id, text: node.text, children }
}

/** Parent → children from tree edges. Connection source is the parent. */
export function interactionTreeFromDiagram(
  nodes: readonly DiagramNode[],
  connections: readonly Connection[]
): InteractionTreeNode | null {
  const usable = nodes.filter((node) => node.type !== 'summary')
  if (usable.length === 0) return null
  const byId = new Map(usable.map((node) => [node.id, node]))
  const childIds = new Map<string, string[]>()
  const hasParent = new Set<string>()

  function link(parentId: string, childId: string): void {
    if (parentId === childId || !byId.has(parentId) || !byId.has(childId)) return
    const kids = childIds.get(parentId) ?? []
    if (!kids.includes(childId)) kids.push(childId)
    childIds.set(parentId, kids)
    hasParent.add(childId)
  }

  for (const edge of connections) {
    if (!isMindMapTreeConnection(edge)) continue
    link(edge.source, edge.target)
  }
  for (const node of usable) {
    if (node.parentId) link(node.parentId, node.id)
  }

  const visiting = new Set<string>()
  const placed = new Set<string>()
  function build(id: string): InteractionTreeNode | null {
    if (visiting.has(id) || placed.has(id)) return null
    const node = byId.get(id)
    if (!node) return null
    visiting.add(id)
    placed.add(id)
    const children = (childIds.get(id) ?? [])
      .map((childId) => build(childId))
      .filter((child): child is InteractionTreeNode => child !== null)
    visiting.delete(id)
    return prune({ id, text: nodeLabel(node), children })
  }

  const topic = usable.find((node) => node.id === 'topic')
  if (topic) return build(topic.id)

  const roots = usable.filter((node) => !hasParent.has(node.id))
  const built = roots
    .map((node) => build(node.id))
    .filter((node): node is InteractionTreeNode => node !== null)
  if (built.length === 0) return null
  if (built.length === 1) return built[0]
  return { id: 'topic', text: '', children: built }
}

export function countPracticeNodes(tree: InteractionTreeNode): number {
  return tree.children.reduce((sum, child) => sum + 1 + countPracticeNodes(child), 0)
}

function subtreeIds(node: InteractionTreeNode): string[] {
  return [node.id, ...node.children.flatMap((child) => subtreeIds(child))]
}

/** One overview card, then one card per main branch. Empty ids mean the whole map. */
export function buildTourSteps(
  tree: InteractionTreeNode,
  copy: Pick<ClassroomInteractionCopy, 'overview' | 'centerLead' | 'branchLead'>
): ClassroomTourStep[] {
  const branchNames = tree.children.map((child) => child.text).filter(Boolean)
  const steps: ClassroomTourStep[] = [
    {
      title: copy.overview,
      body: [tree.text ? `${copy.centerLead}${tree.text}` : '', branchNames.join('、')]
        .filter(Boolean)
        .join('。'),
      ids: [],
    },
  ]
  for (const child of tree.children) {
    const names = child.children.map((item) => item.text).filter(Boolean)
    steps.push({
      title: child.text || copy.overview,
      body: names.length ? `${copy.branchLead}${names.join('、')}` : child.text,
      ids: subtreeIds(child).concat(tree.id ? [tree.id] : []),
    })
  }
  return steps
}

/** Pair main branches so a compare task can light two sides at once. */
export function buildCompareSteps(tree: InteractionTreeNode, lead: string): ClassroomTourStep[] {
  const steps: ClassroomTourStep[] = []
  const branches = tree.children
  for (let index = 0; index < branches.length; index += 1) {
    for (let next = index + 1; next < branches.length; next += 1) {
      const left = branches[index]
      const right = branches[next]
      if (!left || !right) continue
      steps.push({
        title: [left.text, right.text].filter(Boolean).join(' / ') || lead,
        body: `${lead}${[left.text, right.text].filter(Boolean).join('、')}`,
        ids: [...subtreeIds(left), ...subtreeIds(right), tree.id].filter(Boolean),
      })
    }
  }
  return steps
}

export interface SceneMeasure {
  x: number
  y: number
  w: number
  h: number
}

function isTopicNode(node: DiagramNode): boolean {
  return node.id === 'topic' || node.type === 'topic'
}

function paint(node: DiagramNode, topic: boolean): { fill: string; border: string; color: string } {
  const style = node.style
  return {
    fill: style?.backgroundColor?.trim() || (topic ? '#1976d2' : '#ffffff'),
    border: style?.borderColor?.trim() || (topic ? '#1565c0' : '#90caf9'),
    color: style?.textColor?.trim() || (topic ? '#ffffff' : '#1c1917'),
  }
}

function radiusOf(node: DiagramNode): number {
  if (typeof node.style?.borderRadius === 'number') return node.style.borderRadius
  if (node.style?.nodeShape === 'rectangle') return 8
  return 999
}

/** Live mind-map geometry. `measured` comes from the editor's rendered nodes. */
export function sceneFromDiagram(
  nodes: readonly DiagramNode[],
  connections: readonly Connection[],
  measured: ReadonlyMap<string, SceneMeasure>,
  diagramStyleId?: string | null
): { nodes: ClassroomSceneNode[]; edges: ClassroomSceneEdge[] } {
  const usable = nodes.filter((node) => node.type !== 'summary')
  const sceneNodes: ClassroomSceneNode[] = usable.map((node) => {
    const topic = isTopicNode(node)
    const box = measured.get(node.id)
    const colors = paint(node, topic)
    return {
      id: node.id,
      text: nodeLabel(node),
      x: box?.x ?? node.position?.x ?? 0,
      y: box?.y ?? node.position?.y ?? 0,
      w: box?.w ?? node.style?.width ?? (topic ? 148 : 128),
      h: box?.h ?? node.style?.height ?? (topic ? 52 : 40),
      ...colors,
      radius: radiusOf(node),
      topic,
      fontSize: node.style?.fontSize ?? (topic ? 18 : 14),
      fontWeight: node.style?.fontWeight === 'bold' ? '700' : '500',
      fontFamily: node.style?.fontFamily?.trim() || 'inherit',
      borderWidth: node.style?.borderWidth ?? 2,
      padding: '4px 12px',
      shadow: '',
    }
  })
  return {
    nodes: sceneNodes,
    edges: mindMapPreviewEdges(sceneNodes, nodes, connections, diagramStyleId),
  }
}

function cssEscapeId(id: string): string {
  if (typeof CSS !== 'undefined' && typeof CSS.escape === 'function') return CSS.escape(id)
  return id.replace(/["\\]/g, '\\$&')
}

function usableColor(value: string, fallback: string): string {
  if (!value || value === 'transparent' || value === 'rgba(0, 0, 0, 0)') return fallback
  return value
}

/** Copy painted node colors. Edge geometry stays on the mind-map bracket paths. */
export function applyRenderedLook(
  scene: { nodes: ClassroomSceneNode[] },
  flowRoot: ParentNode
): void {
  for (const node of scene.nodes) {
    const host = flowRoot.querySelector<HTMLElement>(
      `.vue-flow__node[data-id="${cssEscapeId(node.id)}"]`
    )
    if (!host) continue
    const painted = host.querySelector<HTMLElement>('.topic-node, .branch-node') ?? host
    const style = getComputedStyle(painted)
    node.fill = usableColor(style.backgroundColor, node.fill)
    node.border = usableColor(style.borderTopColor, node.border)
    node.color = usableColor(style.color, node.color)
    const radius = Number.parseFloat(style.borderTopLeftRadius)
    if (Number.isFinite(radius)) node.radius = radius
    const fontSize = Number.parseFloat(style.fontSize)
    if (Number.isFinite(fontSize) && fontSize > 0) node.fontSize = fontSize
    if (style.fontWeight) node.fontWeight = style.fontWeight
    if (style.fontFamily) node.fontFamily = style.fontFamily.replace(/"/g, "'")
    const borderWidth = Number.parseFloat(style.borderTopWidth)
    if (Number.isFinite(borderWidth)) node.borderWidth = borderWidth
    if (style.padding) node.padding = style.padding
    node.shadow = style.boxShadow && style.boxShadow !== 'none' ? style.boxShadow : ''
  }
}
