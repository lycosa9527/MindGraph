/**
 * Mind-map and tree-map node actions for the canvas context menu.
 */
import type { InsertLabel } from '@/diagramBilingual/insertLabel'
import type { MindGraphNode } from '@/types'
import { canSaveMindMapNodeAsDiagram } from '@/utils/mindMapBranchAsDiagramSpec'
import {
  TREE_TOPIC_NODE_ID,
  isTreeMapCategoryNode,
  isTreeMapLeafNode,
  readTreeParentCategoryId,
} from '@/utils/treeMapIdentity'

type ContextMenuNodeItem = {
  label?: string
  labelKey?: string
  action?: () => void
  disabled?: boolean
  divider?: boolean
}

type MindMapNodeMenuStore = {
  addMindMapChild: (nodeId: string, label: InsertLabel) => boolean
  addMindMapBranch: (
    side: 'left' | 'right' | null | undefined,
    branchLabel: InsertLabel,
    childLabel: InsertLabel
  ) => boolean
  pushHistory: (label: string) => void
}

type TreeMapNodeMenuStore = {
  addTreeMapChild: (categoryId: string, label: InsertLabel) => boolean
  addTreeMapCategory: (label: InsertLabel) => boolean
}

export function appendMindMapNodeContextMenuItems(options: {
  items: { push: (...items: ContextMenuNodeItem[]) => number }
  node: MindGraphNode
  diagramStore: MindMapNodeMenuStore
  t: (key: string) => string
  nodeLabel: (key: string) => InsertLabel
  close: () => void
  saveBranchAsDiagram: (nodeId: string) => void
}): void {
  const { items, node, diagramStore, t, nodeLabel, close, saveBranchAsDiagram } = options
  if (node.id !== 'topic') {
    items.push({
      label: t('diagram.contextMenu.addChild'),
      labelKey: 'diagram.contextMenu.addChild',
      action: () => {
        if (diagramStore.addMindMapChild(node.id, nodeLabel('diagram.newChild'))) {
          diagramStore.pushHistory(t('diagram.history.addChild'))
        }
        close()
      },
    })
  }
  items.push({
    label: t('diagram.contextMenu.addBranch'),
    labelKey: 'diagram.contextMenu.addBranch',
    action: () => {
      const childText = nodeLabel('diagram.newChild')
      if (diagramStore.addMindMapBranch(undefined, nodeLabel('diagram.newBranch'), childText)) {
        diagramStore.pushHistory(t('diagram.history.addBranch'))
      }
      close()
    },
  })
  if (canSaveMindMapNodeAsDiagram(node)) {
    items.push({
      label: t('diagram.contextMenu.saveBranchAsDiagram'),
      labelKey: 'diagram.contextMenu.saveBranchAsDiagram',
      action: () => {
        close()
        saveBranchAsDiagram(node.id)
      },
    })
  }
  items.push({ divider: true })
}

export function appendTreeMapNodeContextMenuItems(options: {
  items: { push: (...items: ContextMenuNodeItem[]) => number }
  node: MindGraphNode
  diagramStore: TreeMapNodeMenuStore
  t: (key: string) => string
  nodeLabel: (key: string) => InsertLabel
  close: () => void
  notifySuccess: (key: string) => void
  notifyWarning: (key: string) => void
}): void {
  const { items, node, diagramStore, t, nodeLabel, close, notifySuccess, notifyWarning } = options
  const canAddItem =
    node.id !== TREE_TOPIC_NODE_ID && (isTreeMapCategoryNode(node) || isTreeMapLeafNode(node))
  if (canAddItem) {
    items.push({
      label: t('canvas.toolbar.addTreeItem'),
      labelKey: 'canvas.toolbar.addTreeItem',
      action: () => {
        const categoryId = isTreeMapCategoryNode(node) ? node.id : readTreeParentCategoryId(node)
        if (categoryId && diagramStore.addTreeMapChild(categoryId, nodeLabel('diagram.newItem'))) {
          notifySuccess('canvas.toolbar.childAdded')
        } else {
          notifyWarning('canvas.toolbar.selectTreeBranchForChild')
        }
        close()
      },
    })
  }
  items.push({
    label: t('canvas.toolbar.addBranch'),
    labelKey: 'canvas.toolbar.addBranch',
    action: () => {
      if (diagramStore.addTreeMapCategory(nodeLabel('diagram.newCategory'))) {
        notifySuccess('canvas.toolbar.branchAdded')
      }
      close()
    },
  })
  items.push({ divider: true })
}
