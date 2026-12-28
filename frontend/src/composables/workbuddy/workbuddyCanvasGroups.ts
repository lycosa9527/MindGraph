/**
 * Diagram-specific node groups so WorkBuddy can tell slots apart by id.
 */
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { conceptMapRelationshipsFromCanvas } from '@/utils/conceptMapPersist'

import type { WorkbuddyNodeRole, WorkbuddyNodeView } from './workbuddyCanvasNodeMeta'

type SlimNode = { id: string; text: string; role?: WorkbuddyNodeRole; index?: number }

function slim(view: WorkbuddyNodeView | undefined): SlimNode | null {
  if (!view) return null
  return { id: view.id, text: view.text, role: view.role, index: view.index }
}

function byRole(views: readonly WorkbuddyNodeView[], role: WorkbuddyNodeRole): SlimNode[] {
  return views
    .filter((view) => view.role === role)
    .sort((a, b) => (a.index ?? 0) - (b.index ?? 0))
    .map((view) => ({ id: view.id, text: view.text, role: view.role, index: view.index }))
}

function childrenOf(
  views: readonly WorkbuddyNodeView[],
  parentId: string,
  role?: WorkbuddyNodeRole
): SlimNode[] {
  return views
    .filter((view) => view.parent_id === parentId && (!role || view.role === role))
    .sort((a, b) => (a.index ?? 0) - (b.index ?? 0))
    .map((view) => ({ id: view.id, text: view.text, role: view.role, index: view.index }))
}

function mindTree(
  views: readonly WorkbuddyNodeView[],
  parentId: string
): Array<SlimNode & { children: ReturnType<typeof mindTree> }> {
  return views
    .filter((view) => view.parent_id === parentId && view.role !== 'summary')
    .map((view) => ({
      id: view.id,
      text: view.text,
      role: view.role,
      index: view.index,
      children: mindTree(views, view.id),
    }))
}

export function workbuddyDiagramGroups(
  views: readonly WorkbuddyNodeView[]
): Record<string, unknown> {
  const store = useDiagramSession()
  const type = store.type
  if (type === 'circle_map') {
    return {
      topic: slim(views.find((view) => view.role === 'topic')),
      boundary: slim(views.find((view) => view.role === 'boundary')),
      contexts: byRole(views, 'context'),
    }
  }
  if (type === 'bubble_map') {
    return {
      topic: slim(views.find((view) => view.role === 'topic')),
      attributes: byRole(views, 'attribute'),
    }
  }
  if (type === 'double_bubble_map') {
    return {
      left_topic: slim(views.find((view) => view.role === 'left_topic')),
      right_topic: slim(views.find((view) => view.role === 'right_topic')),
      similarities: byRole(views, 'similarity'),
      left_differences: byRole(views, 'left_difference'),
      right_differences: byRole(views, 'right_difference'),
    }
  }
  if (type === 'tree_map') {
    const categories = views
      .filter((view) => view.role === 'category')
      .sort((a, b) => (a.index ?? 0) - (b.index ?? 0))
      .map((category) => ({
        id: category.id,
        text: category.text,
        index: category.index,
        leaves: childrenOf(views, category.id, 'leaf'),
      }))
    return {
      topic: slim(views.find((view) => view.role === 'topic')),
      dimension: slim(views.find((view) => view.role === 'dimension')),
      categories,
    }
  }
  if (type === 'brace_map') {
    const parts = views
      .filter((view) => view.role === 'part')
      .sort((a, b) => (a.index ?? 0) - (b.index ?? 0))
      .map((part) => ({
        id: part.id,
        text: part.text,
        index: part.index,
        subparts: childrenOf(views, part.id, 'subpart'),
      }))
    return {
      whole: slim(views.find((view) => view.role === 'whole')),
      dimension: slim(views.find((view) => view.role === 'dimension')),
      parts,
    }
  }
  if (type === 'flow_map') {
    const steps = views
      .filter((view) => view.role === 'step')
      .sort((a, b) => (a.index ?? 0) - (b.index ?? 0))
      .map((step) => ({
        id: step.id,
        text: step.text,
        index: step.index,
        substeps: childrenOf(views, step.id, 'substep'),
      }))
    return {
      topic: slim(views.find((view) => view.role === 'topic')),
      steps,
    }
  }
  if (type === 'multi_flow_map') {
    return {
      event: slim(views.find((view) => view.role === 'event')),
      causes: byRole(views, 'cause'),
      effects: byRole(views, 'effect'),
    }
  }
  if (type === 'bridge_map') {
    const left = byRole(views, 'pair_left')
    const right = byRole(views, 'pair_right')
    const pairs = left.map((item) => ({
      index: item.index,
      left: item,
      right: right.find((row) => row.index === item.index) ?? null,
    }))
    return {
      dimension: slim(views.find((view) => view.role === 'dimension')),
      pairs,
    }
  }
  if (type === 'concept_map') {
    const nodes = store.data?.nodes ?? []
    const connections = store.data?.connections ?? []
    return {
      topic: slim(views.find((view) => view.role === 'topic')),
      concepts: byRole(views, 'concept'),
      linking_phrases: byRole(views, 'linking_phrase'),
      relationships: conceptMapRelationshipsFromCanvas(nodes, connections).map((row) => ({
        from_id: row.from_id,
        to_id: row.to_id,
        label: row.label,
      })),
    }
  }
  const topic = views.find((view) => view.role === 'topic')
  return {
    topic: slim(topic),
    branches: topic ? mindTree(views, topic.id) : [],
    summaries: byRole(views, 'summary'),
  }
}
