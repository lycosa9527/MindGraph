import { diagramTopicSlots, topicCenterNodeId } from '@/composables/training/trainingTopicOptions'
import type { TrainingTopicOption } from '@/types/training'

export type TrainingTopicDiagramTarget = {
  type?: string | null
  data?: { nodes?: Array<{ id: string; type?: string }> } | null
  updateNode: (nodeId: string, updates: { text: string }) => boolean
}

function writePair(session: TrainingTopicDiagramTarget, left: string, right: string): void {
  if (left) session.updateNode('left-topic', { text: left })
  if (right) session.updateNode('right-topic', { text: right })
}

function writeCenter(session: TrainingTopicDiagramTarget, diagramType: string, text: string): void {
  const nodeId = topicCenterNodeId(diagramType)
  if (session.updateNode(nodeId, { text })) return
  if (nodeId !== 'topic' && session.updateNode('topic', { text })) return
  const nodes = session.data?.nodes || []
  const hit =
    nodes.find((node) => node.type === 'topic' || node.type === 'center') ||
    nodes.find((node) => node.id.endsWith('-topic') || node.id === 'event')
  if (hit) session.updateNode(hit.id, { text })
}

export function applyTrainingTopicToDiagram(
  session: TrainingTopicDiagramTarget,
  option: TrainingTopicOption,
  diagramType?: string | null
): void {
  const left = (option.item_a || '').trim()
  const right = (option.item_b || '').trim()
  const type = (diagramType || session.type || '').trim()
  const slots = diagramTopicSlots(type)
  const paired = type ? slots[0] === 'itemA' && slots[1] === 'itemB' : Boolean(left || right)
  if (paired) {
    writePair(session, left, right)
    return
  }
  const topic =
    slots.length > 1
      ? right || left || (option.prompt || option.label || '').trim()
      : (option.prompt || option.label || '').trim()
  if (!topic) return
  writeCenter(session, type, topic)
}
