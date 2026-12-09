<script setup lang="ts">
/**
 * ContextMenu - Custom right-click context menu for diagram canvas
 * Replaces browser's default context menu with custom actions
 */
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { useLanguage, useNotifications } from '@/composables'
import { eventBus } from '@/composables/core/useEventBus'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  BRANCH_NODE_HEIGHT,
  DEFAULT_CENTER_Y,
  DEFAULT_NODE_WIDTH,
  DEFAULT_PADDING,
} from '@/composables/diagrams/layoutConfig'
import { nodeAnimKey } from '@/config/trainingElementAnims'
import {
  type InsertLabel,
  diagramInsertLabel,
  insertLabelFields,
} from '@/diagramBilingual/insertLabel'
import { useUIStore } from '@/stores'
import { doubleBubbleDeleteKeepWarningKey } from '@/stores/diagram/doubleBubbleMapOps'
import { isProtectedClipboardNode } from '@/stores/diagram/hierarchicalClipboardExtract'
import { isDiagramPresentationReadOnly } from '@/stores/diagram/presentationReadOnlyGuard'
import type { DiagramNode, MindGraphNode } from '@/types'
import {
  isBridgeMapPairNode,
  readBridgePairIndex,
  takeBridgeMapStableId,
} from '@/utils/bridgeMapIdentity'
import { takeBubbleMapStableId } from '@/utils/bubbleMapIdentity'
import { takeCircleMapStableId } from '@/utils/circleMapIdentity'
import { readDoubleBubbleRole } from '@/utils/doubleBubbleMapIdentity'
import { isMultiFlowCauseNode, isMultiFlowEffectNode } from '@/utils/multiFlowMapIdentity'
import { takeMultiFlowMapStableId } from '@/utils/multiFlowMapIdentity'
import { isTrainingBuilderPath } from '@/utils/trainingClient'
import {
  TREE_TOPIC_NODE_ID,
  isTreeMapCategoryNode,
  isTreeMapLeafNode,
  readTreeParentCategoryId,
} from '@/utils/treeMapIdentity'

interface MenuItem {
  label?: string
  labelKey?: string
  labelParams?: Record<string, unknown>
  icon?: string
  action?: () => void
  disabled?: boolean
  divider?: boolean
  checked?: boolean
  swatch?: string
  stroke?: string
  sectionHeader?: boolean
}

interface Props {
  visible: boolean
  x: number
  y: number
  node?: MindGraphNode | null
  target?: 'node' | 'pane'
}

const props = withDefaults(defineProps<Props>(), {})

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'paste', payload: { x: number; y: number; anchorNodeId?: string }): void
  (e: 'addConcept', position: { x: number; y: number }): void
}>()

const diagramStore = useDiagramSession()
const route = useRoute()
const uiStore = useUIStore()
const { t } = useLanguage()
const notify = useNotifications()
const menuRef = ref<HTMLElement | null>(null)

function nodeLabel(key: string, named?: Record<string, unknown>): InsertLabel {
  return diagramInsertLabel(diagramStore.data?.languages, key, named)
}

function getDoubleBubbleGroupFromNode(
  node: { id?: string; data?: Record<string, unknown> } | undefined
): 'similarity' | 'leftDiff' | 'rightDiff' | null {
  return node ? readDoubleBubbleRole(node) : null
}

// Build menu items based on context (reactive to UI locale via uiStore.language)
const menuItems = computed<MenuItem[]>(() => {
  void uiStore.language
  if (isDiagramPresentationReadOnly() || Boolean(diagramStore.isReadonly)) return []

  const items: MenuItem[] = []

  if (props.target === 'node' && props.node) {
    const node = props.node
    const nodeData = node.data
    const isTopicNode = nodeData?.nodeType === 'topic'
    const isBoundaryNode = nodeData?.nodeType === 'boundary'

    items.push({
      label: t('diagram.contextMenu.edit'),
      labelKey: 'diagram.contextMenu.edit',
      action: () => {
        emit('close')
        eventBus.emit('node:edit_requested', { nodeId: node.id })
      },
    })

    if (isTrainingBuilderPath(route.path)) {
      const name = typeof node.data?.label === 'string' ? node.data.label : ''
      items.push({
        labelKey: 'training.builder.animAdd',
        action: () => {
          emit('close')
          eventBus.emit('training:anim_target_requested', {
            id: nodeAnimKey(node.id),
            label: name.replace(/\s+/g, ' ').trim().slice(0, 24),
          })
        },
      })
    }

    items.push({
      label: t('diagram.contextMenu.lineBreak'),
      labelKey: 'diagram.contextMenu.lineBreak',
      disabled: isBoundaryNode,
      action: () => {
        emit('close')
        eventBus.emit('node_editor:insert_line_break', { nodeId: node.id })
      },
    })

    items.push({ divider: true })

    items.push({
      label: t('diagram.contextMenu.delete'),
      labelKey: 'diagram.contextMenu.delete',
      action: () => {
        const diagramType = diagramStore.type
        let deleted: boolean
        if (diagramType === 'mindmap' || diagramType === 'mind_map') {
          deleted = diagramStore.removeMindMapNodes([node.id]) > 0
        } else if (diagramType === 'brace_map') {
          deleted = diagramStore.removeBraceMapNodes([node.id]) > 0
        } else if (diagramType === 'double_bubble_map') {
          const outcome = diagramStore.removeDoubleBubbleMapNodes([node.id])
          const keepKey = doubleBubbleDeleteKeepWarningKey(outcome)
          if (keepKey) notify.warningKey(keepKey)
          deleted = outcome.deleted > 0
          if (!deleted && keepKey) emit('close')
        } else if (diagramType === 'tree_map') {
          deleted = diagramStore.removeTreeMapNodes([node.id]) > 0
        } else {
          deleted = diagramStore.removeNode(node.id)
        }
        if (deleted) {
          if (
            diagramType !== 'tree_map' &&
            diagramType !== 'mindmap' &&
            diagramType !== 'mind_map'
          ) {
            diagramStore.pushHistory(t('diagram.history.deleteNode'))
          }
          emit('close')
        }
      },
      disabled: isTopicNode || isBoundaryNode,
    })

    items.push({ divider: true })

    if (diagramStore.type === 'multi_flow_map') {
      if (isMultiFlowCauseNode(node)) {
        items.push({
          label: t('diagram.contextMenu.addCause'),
          labelKey: 'diagram.contextMenu.addCause',
          action: () => {
            const claimed = new Set(
              (diagramStore.data?.nodes ?? []).map((n) => n.id).filter(Boolean)
            )
            diagramStore.addNode({
              id: takeMultiFlowMapStableId(claimed),
              ...insertLabelFields(nodeLabel('diagram.flow.newCause')),
              type: 'flow',
              position: { x: 0, y: 0 },
              category: 'causes',
            } as DiagramNode & { category?: string })
            diagramStore.pushHistory(t('diagram.history.addCause'))
            emit('close')
          },
        })
      } else if (isMultiFlowEffectNode(node)) {
        items.push({
          label: t('diagram.contextMenu.addEffect'),
          labelKey: 'diagram.contextMenu.addEffect',
          action: () => {
            const claimed = new Set(
              (diagramStore.data?.nodes ?? []).map((n) => n.id).filter(Boolean)
            )
            diagramStore.addNode({
              id: takeMultiFlowMapStableId(claimed),
              ...insertLabelFields(nodeLabel('diagram.flow.newEffect')),
              type: 'flow',
              position: { x: 0, y: 0 },
              category: 'effects',
            } as DiagramNode & { category?: string })
            diagramStore.pushHistory(t('diagram.history.addEffect'))
            emit('close')
          },
        })
      }

      items.push({ divider: true })
    }

    if (diagramStore.type === 'double_bubble_map') {
      const group = getDoubleBubbleGroupFromNode(node)
      if (group) {
        const spec = diagramStore.getDoubleBubbleSpecFromData()
        if (spec) {
          const similarities = (spec.similarities as string[]) || []
          const leftDifferences = (spec.leftDifferences as string[]) || []
          const rightDifferences = (spec.rightDifferences as string[]) || []
          const newSimText = nodeLabel('diagram.doubleBubble.similarityN', {
            n: similarities.length + 1,
          })
          const pairIndex = Math.max(leftDifferences.length, rightDifferences.length) + 1
          const newLeftText = nodeLabel('diagram.doubleBubble.differenceAn', { n: pairIndex })
          const newRightText = nodeLabel('diagram.doubleBubble.differenceBn', { n: pairIndex })
          const text = group === 'similarity' ? newSimText : newLeftText
          const pairText = group === 'similarity' ? undefined : newRightText
          items.push({
            label: t('diagram.contextMenu.addToGroup'),
            labelKey: 'diagram.contextMenu.addToGroup',
            action: () => {
              if (diagramStore.addDoubleBubbleMapNode(group, text, pairText)) {
                diagramStore.pushHistory(t('diagram.history.addNode'))
              }
              emit('close')
            },
          })
        }
        items.push({ divider: true })
      }
    }

    if (diagramStore.type === 'mindmap' || diagramStore.type === 'mind_map') {
      if (node.id !== 'topic') {
        items.push({
          label: t('diagram.contextMenu.addChild'),
          labelKey: 'diagram.contextMenu.addChild',
          action: () => {
            if (diagramStore.addMindMapChild(node.id, nodeLabel('diagram.newChild'))) {
              diagramStore.pushHistory(t('diagram.history.addChild'))
            }
            emit('close')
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
          emit('close')
        },
      })
      items.push({ divider: true })
    }

    if (diagramStore.type === 'tree_map') {
      const canAddItem =
        node.id !== TREE_TOPIC_NODE_ID && (isTreeMapCategoryNode(node) || isTreeMapLeafNode(node))
      if (canAddItem) {
        items.push({
          label: t('canvas.toolbar.addTreeItem'),
          labelKey: 'canvas.toolbar.addTreeItem',
          action: () => {
            const categoryId = isTreeMapCategoryNode(node)
              ? node.id
              : readTreeParentCategoryId(node)
            if (
              categoryId &&
              diagramStore.addTreeMapChild(categoryId, nodeLabel('diagram.newItem'))
            ) {
              notify.successKey('canvas.toolbar.childAdded')
            } else {
              notify.warningKey('canvas.toolbar.selectTreeBranchForChild')
            }
            emit('close')
          },
        })
      }
      items.push({
        label: t('canvas.toolbar.addBranch'),
        labelKey: 'canvas.toolbar.addBranch',
        action: () => {
          if (diagramStore.addTreeMapCategory(nodeLabel('diagram.newCategory'))) {
            notify.successKey('canvas.toolbar.branchAdded')
          }
          emit('close')
        },
      })
      items.push({ divider: true })
    }

    items.push({
      label: t('diagram.contextMenu.copy'),
      labelKey: 'diagram.contextMenu.copy',
      action: () => {
        const nodeId = props.node?.id
        if (nodeId) {
          diagramStore.selectNodes([nodeId])
          diagramStore.copySelectedNodes([nodeId])
        } else {
          diagramStore.copySelectedNodes()
        }
        emit('close')
      },
      disabled: props.target === 'node' ? false : !diagramStore.hasSelection,
    })

    items.push({
      label: t('diagram.contextMenu.cut'),
      labelKey: 'diagram.contextMenu.cut',
      action: () => {
        const nodeId = props.node?.id
        if (nodeId) {
          diagramStore.selectNodes([nodeId])
          diagramStore.cutSelectedNodes([nodeId])
        } else {
          diagramStore.cutSelectedNodes()
        }
        emit('close')
      },
      disabled:
        props.target === 'node'
          ? isProtectedClipboardNode(props.node?.id ?? '')
          : !diagramStore.hasSelection,
    })

    items.push({
      label: t('diagram.contextMenu.paste'),
      labelKey: 'diagram.contextMenu.paste',
      action: () => {
        emit('paste', {
          x: props.x,
          y: props.y,
          anchorNodeId: props.node?.id,
        })
        emit('close')
      },
      disabled: !diagramStore.canPaste,
    })
  } else if (props.target === 'pane') {
    const diagramType = diagramStore.type
    if (diagramType === 'multi_flow_map') {
      items.push({
        label: t('diagram.contextMenu.addCause'),
        labelKey: 'diagram.contextMenu.addCause',
        action: () => {
          const claimed = new Set((diagramStore.data?.nodes ?? []).map((n) => n.id).filter(Boolean))
          diagramStore.addNode({
            id: takeMultiFlowMapStableId(claimed),
            ...insertLabelFields(nodeLabel('diagram.flow.newCause')),
            type: 'flow',
            position: { x: 0, y: 0 },
            category: 'causes',
          } as DiagramNode & { category?: string })
          diagramStore.pushHistory(t('diagram.history.addCause'))
          emit('close')
        },
      })

      items.push({
        label: t('diagram.contextMenu.addEffect'),
        labelKey: 'diagram.contextMenu.addEffect',
        action: () => {
          const claimed = new Set((diagramStore.data?.nodes ?? []).map((n) => n.id).filter(Boolean))
          diagramStore.addNode({
            id: takeMultiFlowMapStableId(claimed),
            ...insertLabelFields(nodeLabel('diagram.flow.newEffect')),
            type: 'flow',
            position: { x: 0, y: 0 },
            category: 'effects',
          } as DiagramNode & { category?: string })
          diagramStore.pushHistory(t('diagram.history.addEffect'))
          emit('close')
        },
      })
    } else if (diagramType === 'bubble_map') {
      items.push({
        label: t('diagram.contextMenu.addAttribute'),
        labelKey: 'diagram.contextMenu.addAttribute',
        action: () => {
          if (!diagramStore.data?.nodes) {
            notify.warningKey('diagram.contextMenu.warningCreateDiagramFirst')
            emit('close')
            return
          }
          const claimed = new Set(diagramStore.data.nodes.map((n) => n.id).filter(Boolean))
          diagramStore.addNode({
            id: takeBubbleMapStableId(claimed),
            ...insertLabelFields(nodeLabel('diagram.newAttribute')),
            type: 'bubble',
            position: { x: 0, y: 0 },
          })
          diagramStore.pushHistory(t('diagram.history.addAttribute'))
          emit('close')
        },
      })
    } else if (diagramType === 'circle_map') {
      items.push({
        label: t('diagram.contextMenu.addNode'),
        labelKey: 'diagram.contextMenu.addNode',
        action: () => {
          if (!diagramStore.data?.nodes) {
            notify.warningKey('diagram.contextMenu.warningCreateDiagramFirst')
            emit('close')
            return
          }
          const claimed = new Set(diagramStore.data.nodes.map((n) => n.id).filter(Boolean))
          diagramStore.addNode({
            id: takeCircleMapStableId(claimed),
            ...insertLabelFields(nodeLabel('diagram.contextMenu.circleNewIdea')),
            type: 'bubble',
            position: { x: 0, y: 0 },
          })
          diagramStore.pushHistory(t('diagram.history.addNode'))
          emit('close')
        },
      })
    } else if (diagramType === 'concept_map') {
      items.push({
        label: t('diagram.contextMenu.addConcept'),
        labelKey: 'diagram.contextMenu.addConcept',
        action: () => {
          emit('addConcept', { x: props.x, y: props.y })
          emit('close')
        },
      })
    } else if (diagramType === 'bridge_map') {
      items.push({
        label: t('diagram.contextMenu.addNode'),
        labelKey: 'diagram.contextMenu.addNode',
        action: () => {
          if (!diagramStore.data?.nodes) {
            notify.warningKey('diagram.contextMenu.warningCreateDiagramFirst')
            emit('close')
            return
          }
          const pairNodes = diagramStore.data.nodes.filter((n) => isBridgeMapPairNode(n))
          let maxPairIndex = -1
          pairNodes.forEach((node) => {
            const pairIndex = readBridgePairIndex(node)
            if (pairIndex > maxPairIndex) maxPairIndex = pairIndex
          })
          const newPairIndex = maxPairIndex + 1
          const claimed = new Set(diagramStore.data.nodes.map((n) => n.id).filter(Boolean))
          const centerY = DEFAULT_CENTER_Y
          const gapBetweenPairs = 50
          const verticalGap = 5
          const nodeWidth = DEFAULT_NODE_WIDTH
          const nodeHeight = BRANCH_NODE_HEIGHT
          const gapFromLabelRight = 10
          const estimatedLabelWidth = 100
          const startX = DEFAULT_PADDING + estimatedLabelWidth + gapFromLabelRight
          let nextX = startX
          if (pairNodes.length > 0) {
            const rightmostNode = pairNodes.reduce((rightmost, node) => {
              if (!rightmost) return node
              const rightmostX = rightmost.position?.x || 0
              const nodeX = node.position?.x || 0
              return nodeX > rightmostX ? node : rightmost
            })
            const rightmostX = rightmostNode.position?.x || startX
            nextX = rightmostX + nodeWidth + gapBetweenPairs
          }
          const leftNodeY = centerY - verticalGap - nodeHeight
          const rightNodeY = centerY + verticalGap
          const leftNode: DiagramNode = {
            id: takeBridgeMapStableId(claimed),
            ...insertLabelFields(nodeLabel('diagram.contextMenu.bridgeItemA')),
            type: 'branch',
            position: { x: nextX, y: leftNodeY },
            data: {
              pairIndex: newPairIndex,
              position: 'left',
              diagramType: 'bridge_map',
            },
          }
          const rightNode: DiagramNode = {
            id: takeBridgeMapStableId(claimed),
            ...insertLabelFields(nodeLabel('diagram.contextMenu.bridgeItemB')),
            type: 'branch',
            position: { x: nextX, y: rightNodeY },
            data: {
              pairIndex: newPairIndex,
              position: 'right',
              diagramType: 'bridge_map',
            },
          }
          diagramStore.addNode(leftNode)
          diagramStore.addNode(rightNode)
          diagramStore.pushHistory(t('diagram.history.addAnalogyPair'))
          emit('close')
        },
      })
    } else if (diagramType === 'double_bubble_map') {
      const selectedId = diagramStore.selectedNodes[0]
      const selectedNode = selectedId
        ? diagramStore.data?.nodes.find((n) => n.id === selectedId)
        : undefined
      const group = getDoubleBubbleGroupFromNode(selectedNode)
      items.push({
        label: t('diagram.contextMenu.addNode'),
        labelKey: 'diagram.contextMenu.addNode',
        action: () => {
          if (!group) {
            notify.warningKey('diagram.contextMenu.warningSelectSimilarityOrDiff')
            emit('close')
            return
          }
          const spec = diagramStore.getDoubleBubbleSpecFromData()
          if (!spec) {
            emit('close')
            return
          }
          const similarities = (spec.similarities as string[]) || []
          const leftDifferences = (spec.leftDifferences as string[]) || []
          const rightDifferences = (spec.rightDifferences as string[]) || []
          const newSimText = nodeLabel('diagram.doubleBubble.similarityN', {
            n: similarities.length + 1,
          })
          const pairIndex = Math.max(leftDifferences.length, rightDifferences.length) + 1
          const newLeftText = nodeLabel('diagram.doubleBubble.differenceAn', { n: pairIndex })
          const newRightText = nodeLabel('diagram.doubleBubble.differenceBn', { n: pairIndex })
          const text = group === 'similarity' ? newSimText : newLeftText
          const pairText = group === 'similarity' ? undefined : newRightText
          if (diagramStore.addDoubleBubbleMapNode(group, text, pairText)) {
            diagramStore.pushHistory(t('diagram.history.addNode'))
          }
          emit('close')
        },
        disabled: !group,
      })
    } else {
      items.push({
        label: t('diagram.contextMenu.addNode'),
        labelKey: 'diagram.contextMenu.addNode',
        action: () => {
          notify.infoKey('diagram.contextMenu.infoAddNodeSoon')
          emit('close')
        },
      })
    }

    items.push({ divider: true })

    items.push({
      label: t('diagram.contextMenu.paste'),
      labelKey: 'diagram.contextMenu.paste',
      action: () => {
        emit('paste', { x: props.x, y: props.y })
        emit('close')
      },
      disabled: !diagramStore.canPaste,
    })
  }

  return items.filter((item) => !item.divider || items.indexOf(item) < items.length - 1)
})

// Close menu when clicking outside
function handleClickOutside(event: MouseEvent) {
  if (menuRef.value && !menuRef.value.contains(event.target as Node)) {
    emit('close')
  }
}

// Close menu on Escape key
function handleKeyDown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    emit('close')
  }
}

// Position menu to stay within viewport
const menuStyle = computed(() => {
  if (!menuRef.value) {
    return {
      left: `${props.x}px`,
      top: `${props.y}px`,
    }
  }

  const rect = menuRef.value.getBoundingClientRect()
  const viewportWidth = window.innerWidth
  const viewportHeight = window.innerHeight

  let left = props.x
  let top = props.y

  // Adjust if menu would overflow right edge
  if (left + rect.width > viewportWidth) {
    left = viewportWidth - rect.width - 10
  }

  // Adjust if menu would overflow bottom edge
  if (top + rect.height > viewportHeight) {
    top = viewportHeight - rect.height - 10
  }

  // Ensure menu doesn't go off left or top edges
  left = Math.max(10, left)
  top = Math.max(10, top)

  return {
    left: `${left}px`,
    top: `${top}px`,
  }
})

function addOutsideListeners(): void {
  document.addEventListener('mousedown', handleClickOutside, true)
  document.addEventListener('keydown', handleKeyDown)
  document.addEventListener('contextmenu', preventDefault)
}

function removeOutsideListeners(): void {
  document.removeEventListener('mousedown', handleClickOutside, true)
  document.removeEventListener('keydown', handleKeyDown)
  document.removeEventListener('contextmenu', preventDefault)
}

// Add/remove listeners when menu visibility changes (not just on mount)
watch(
  () => props.visible,
  (visible) => {
    if (visible) {
      addOutsideListeners()
    } else {
      removeOutsideListeners()
    }
  },
  { immediate: true }
)

onUnmounted(() => {
  removeOutsideListeners()
})

function preventDefault(event: Event) {
  event.preventDefault()
}

function handleItemClick(item: MenuItem) {
  if (!item.disabled && !item.divider && item.action) {
    item.action()
  }
}
</script>

<template>
  <Teleport to="body">
    <Transition name="context-menu">
      <div
        v-if="visible"
        ref="menuRef"
        class="context-menu"
        :style="menuStyle"
        @contextmenu.prevent
      >
        <div
          v-for="(item, index) in menuItems"
          :key="index"
          class="context-menu-item"
          :class="{
            disabled: item.disabled,
            divider: item.divider,
            'swatch-pick': !!item.swatch,
            'section-title-row': item.sectionHeader && !item.action,
          }"
          @click="handleItemClick(item)"
        >
          <template v-if="item.divider" />
          <template v-else-if="item.swatch">
            <span class="context-menu-check">{{ item.checked ? '✓' : '' }}</span>
            <span
              class="context-menu-swatch"
              :style="{ backgroundColor: item.swatch }"
            />
          </template>
          <template v-else>
            <span
              v-if="item.checked !== undefined"
              class="context-menu-check"
              >{{ item.checked ? '✓' : '' }}</span
            >
            <span
              v-if="item.label"
              class="context-menu-label"
              :class="{
                'is-section-title': item.sectionHeader,
              }"
            >
              <I18nText
                v-if="item.labelKey"
                :k="item.labelKey"
                :params="item.labelParams"
              />
              <template v-else>{{ item.label }}</template>
            </span>
          </template>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.context-menu {
  position: fixed;
  z-index: 10000;
  min-width: 160px;
  background: white;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  padding: 4px 0;
  font-size: 14px;
  user-select: none;
}

.dark .context-menu {
  background: #1f2937;
  border-color: #374151;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
}

.context-menu-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.context-menu-check {
  width: 1.25rem;
  flex-shrink: 0;
  text-align: center;
  font-size: 12px;
  color: #059669;
}

.dark .context-menu-check {
  color: #34d399;
}

.context-menu-swatch {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 2px solid #e5e7eb;
  flex-shrink: 0;
  box-sizing: border-box;
}

.dark .context-menu-swatch {
  border-color: #4b5563;
}

.context-menu-label.is-section-title {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: #9ca3af;
}

.dark .context-menu-label.is-section-title {
  color: #6b7280;
}

.context-menu-item.section-title-row {
  cursor: default;
  padding-top: 10px;
  padding-bottom: 4px;
}

.context-menu-item.section-title-row:hover {
  background-color: transparent !important;
}

.context-menu-item.swatch-pick {
  padding-top: 4px;
  padding-bottom: 4px;
}

.context-menu-item:hover:not(.disabled):not(.divider) {
  background-color: #f3f4f6;
}

.dark .context-menu-item:hover:not(.disabled):not(.divider) {
  background-color: #374151;
}

.context-menu-item.disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.context-menu-item.divider {
  display: block;
  height: 1px;
  padding: 0;
  margin: 4px 0;
  background-color: #e5e7eb;
  cursor: default;
}

.dark .context-menu-item.divider {
  background-color: #374151;
}

.context-menu-label {
  display: block;
  color: #374151;
}

.dark .context-menu-label {
  color: #d1d5db;
}

/* Transition animations */
.context-menu-enter-active,
.context-menu-leave-active {
  transition:
    opacity 0.15s ease,
    transform 0.15s ease;
}

.context-menu-enter-from {
  opacity: 0;
  transform: scale(0.95);
}

.context-menu-leave-to {
  opacity: 0;
  transform: scale(0.95);
}
</style>
