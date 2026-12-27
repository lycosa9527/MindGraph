<script setup lang="ts">
/**
 * Non-blocking step-by-step hand-drawn concept map guide anchored directly beside
 * the current target area with a high-craft curved gradient Bézier connector.
 *
 * Step 1 ('focus_question'): points to the Focus Question banner for direct inline typing.
 * Step 2 ('create_node'): points to a subtle double-click target zone in the open canvas
 *   below the Focus Question box, prompting the user to double-click blank space to add a node.
 * Step 3 ('drag_connect'): anchors beside the newly created concept node; prompts the user to
 *   select the node and drag its top blue link handle (≡) into blank space to generate a connected
 *   node — dynamically locking the arrow and pulsing halo onto the handle once selected.
 */
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'

import { GitBranch, MousePointerClick, PenTool, Sparkles, X } from '@lucide/vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  type HanddrawnPromptLayout,
  type HanddrawnRectMetrics,
  computeHanddrawnClusterCardLayout,
  computeHanddrawnCreateNodeTargetRect,
  computeHanddrawnPromptLayout,
  findConceptMapFocusQuestionNode,
  findFirstNonFocusConceptNode,
  hasConnectedConceptMapNodes,
  isNonFocusConceptNode,
  useHanddrawnFocusPrompt,
} from '@/composables/novakConceptMap/useHanddrawnConceptMap'
import {
  getConceptMapFocusQuestionEmptyLabel,
  getConceptMapFocusQuestionSuffix,
  stripConceptMapFocusQuestionPrefix,
} from '@/stores/diagram/diagramDefaultLabels'

const FALLBACK_CARD_WIDTH = 320
const FALLBACK_CARD_HEIGHT = 132
const FALLBACK_FINALE_CARD_WIDTH = 368
const FALLBACK_FINALE_CARD_HEIGHT = 224

const { currentLanguage } = useLanguage()
const diagramStore = useDiagramSession()
const {
  isOpen,
  step,
  focusNodeId,
  targetConceptNodeId,
  advanceToCreateNode,
  advanceToDragConnect,
  advanceToFreeCreate,
  closePrompt,
} = useHanddrawnFocusPrompt()

const layerRef = ref<HTMLElement | null>(null)
const cardRef = ref<HTMLElement | null>(null)
const layout = ref<HanddrawnPromptLayout | null>(null)
const createNodeTargetRect = ref<HanddrawnRectMetrics | null>(null)
const dragHandleHighlightRect = ref<HanddrawnRectMetrics | null>(null)

const isCreateNodeStep = computed(() => step.value === 'create_node')
const isDragConnectStep = computed(() => step.value === 'drag_connect')
const isFreeCreateStep = computed(() => step.value === 'free_create')
const isHandleReady = computed(() => dragHandleHighlightRect.value !== null)

const copy = computed(() => {
  const isRight = layout.value?.side === 'right'
  if (isFreeCreateStep.value) {
    if (currentLanguage.value === 'zh') {
      return {
        stepBadge: '第 4 步 · 自由创作',
        title: '太棒了，你已掌握核心绘制方法！',
        body: '接下来，沿着你的焦点问题自由生长思路吧——双击空白处捕捉新概念，拖拽连线梳理因果与层级，让零散的知识点织成一张清晰、有逻辑的概念网络。',
        hint: '双击空白新建 · 拖拽连线构关系 · 双击文字随时修改',
        targetLabel: '',
        finishBtn: '开始自由创作',
        closeLabel: '关闭提示',
      }
    }
    if (currentLanguage.value === 'zh-tw') {
      return {
        stepBadge: '第 4 步 · 自由創作',
        title: '太棒了，你已掌握核心繪製方法！',
        body: '接下來，沿著你的焦點問題自由延伸思路吧——雙擊空白處捕捉新概念，拖曳連線梳理因果與層級，讓零散的知識點織成一張清晰、有邏輯的概念網絡。',
        hint: '雙擊空白新建 · 拖曳連線構關係 · 雙擊文字隨時修改',
        targetLabel: '',
        finishBtn: '開始自由創作',
        closeLabel: '關閉提示',
      }
    }
    return {
      stepBadge: 'Step 4 · Create Freely',
      title: "You're all set — make it yours!",
      body: 'Keep growing your ideas from your focus question: double-click blank space to capture concepts and drag links to weave a clear, connected knowledge map.',
      hint: 'Double-click to add · Drag to connect · Double-click text to edit',
      targetLabel: '',
      finishBtn: 'Start Creating',
      closeLabel: 'Dismiss hint',
    }
  }

  if (isDragConnectStep.value) {
    if (currentLanguage.value === 'zh') {
      return {
        stepBadge: '第 3 步',
        title: '拖拽生成关联节点',
        body: isHandleReady.value
          ? '按住箭头指向的蓝色拖拽图标（≡），拖到空白处松开即可生成相连的新节点。'
          : '点击选中该节点，再按住节点上方出现的蓝色图标（≡）向外拖拽，即可生成相连的新节点。',
        hint: '按住 Ctrl 拖拽可生成不带连接词的直接连线。',
        targetLabel: '',
        finishBtn: '',
        closeLabel: '关闭提示',
      }
    }
    if (currentLanguage.value === 'zh-tw') {
      return {
        stepBadge: '第 3 步',
        title: '拖曳生成關聯節點',
        body: isHandleReady.value
          ? '按住箭頭指向的藍色拖曳圖示（≡），拖到空白處放開即可生成相連的新節點。'
          : '點擊選中該節點，再按住節點上方出現的藍色圖示（≡）向外拖曳，即可生成相連的新節點。',
        hint: '按住 Ctrl 拖曳可生成不帶連接詞的直接連線。',
        targetLabel: '',
        finishBtn: '',
        closeLabel: '關閉提示',
      }
    }
    return {
      stepBadge: 'Step 3',
      title: 'Drag to Add Linked Node',
      body: isHandleReady.value
        ? 'Drag the highlighted blue handle (≡) into blank space and release to create a linked node.'
        : 'Select the node, then drag the blue handle (≡) above it into blank space to create a linked node.',
      hint: 'Hold Ctrl while dragging for a direct link without a linking phrase.',
      targetLabel: '',
      finishBtn: '',
      closeLabel: 'Dismiss hint',
    }
  }

  if (isCreateNodeStep.value) {
    if (currentLanguage.value === 'zh') {
      return {
        stepBadge: '第 2 步',
        title: '创建概念节点',
        body: '双击画布空白区域，即可生成一个新的概念节点。',
        hint: '建议先在焦点问题下方添加最核心的总概念。',
        targetLabel: '双击空白处新建节点',
        finishBtn: '',
        closeLabel: '关闭提示',
      }
    }
    if (currentLanguage.value === 'zh-tw') {
      return {
        stepBadge: '第 2 步',
        title: '建立概念節點',
        body: '雙擊畫布空白區域，即可生成一個新的概念節點。',
        hint: '建議先在焦點問題下方加入最核心的總概念。',
        targetLabel: '雙擊空白處新建節點',
        finishBtn: '',
        closeLabel: '關閉提示',
      }
    }
    return {
      stepBadge: 'Step 2',
      title: 'Add a Concept Node',
      body: 'Double-click any blank area on the canvas to create a new concept node.',
      hint: 'Start with the most inclusive root concept below the focus question.',
      targetLabel: 'Double-click here',
      finishBtn: '',
      closeLabel: 'Dismiss hint',
    }
  }

  if (currentLanguage.value === 'zh') {
    return {
      stepBadge: '第 1 步',
      title: '输入焦点问题',
      body: isRight
        ? '在左侧焦点问题框内直接输入核心问题，按 Enter 或点击画布完成。'
        : '在右侧焦点问题框内直接输入核心问题，按 Enter 或点击画布完成。',
      hint: '例：为什么地球上会有四季变化？',
      targetLabel: '',
      finishBtn: '',
      closeLabel: '关闭提示',
    }
  }
  if (currentLanguage.value === 'zh-tw') {
    return {
      stepBadge: '第 1 步',
      title: '輸入焦點問題',
      body: isRight
        ? '在左側焦點問題框內直接輸入核心問題，按 Enter 或點擊畫布完成。'
        : '在右側焦點問題框內直接輸入核心問題，按 Enter 或點擊畫布完成。',
      hint: '例：為什麼地球上會有四季變化？',
      targetLabel: '',
      finishBtn: '',
      closeLabel: '關閉提示',
    }
  }
  return {
    stepBadge: 'Step 1',
    title: 'Enter Focus Question',
    body: isRight
      ? 'Type your core question directly inside the Focus Question box on the left, then press Enter.'
      : 'Type your core question directly inside the Focus Question box on the right, then press Enter.',
    hint: 'e.g. Why do we have seasons on Earth?',
    targetLabel: '',
    finishBtn: '',
    closeLabel: 'Dismiss hint',
  }
})

let rafId = 0

function resolveStep3ConceptNodeId(): string | null {
  const nodes = diagramStore.data?.nodes ?? []
  const selectedIds = diagramStore.selectedNodes
  for (const selectedId of selectedIds) {
    const selectedNode = nodes.find((node) => node.id === selectedId)
    if (selectedNode && isNonFocusConceptNode(selectedNode, focusNodeId.value)) {
      return selectedNode.id
    }
  }
  if (targetConceptNodeId.value) {
    const existing = nodes.find((node) => node.id === targetConceptNodeId.value)
    if (existing && isNonFocusConceptNode(existing, focusNodeId.value)) {
      return existing.id
    }
  }
  return findFirstNonFocusConceptNode(nodes, focusNodeId.value)?.id ?? null
}

function measureAnchor(): void {
  if (!isOpen.value) {
    layout.value = null
    createNodeTargetRect.value = null
    dragHandleHighlightRect.value = null
    return
  }
  const layerEl = layerRef.value
  const hostEl = layerEl?.parentElement
  if (!layerEl || !hostEl) return

  const hostRect = hostEl.getBoundingClientRect()
  if (hostRect.width < 1 || hostRect.height < 1) return

  const containerSize = {
    width: hostRect.width,
    height: hostRect.height,
  }
  const cardRect = cardRef.value?.getBoundingClientRect()
  const cardSize = {
    width: cardRect && cardRect.width > 1 ? cardRect.width : FALLBACK_CARD_WIDTH,
    height: cardRect && cardRect.height > 1 ? cardRect.height : FALLBACK_CARD_HEIGHT,
  }

  if (step.value === 'free_create') {
    createNodeTargetRect.value = null
    dragHandleHighlightRect.value = null
    const finaleCardSize = {
      width: cardRect && cardRect.width > 1 ? cardRect.width : FALLBACK_FINALE_CARD_WIDTH,
      height: cardRect && cardRect.height > 1 ? cardRect.height : FALLBACK_FINALE_CARD_HEIGHT,
    }

    const nodes = diagramStore.data?.nodes ?? []
    let minLeft = Infinity
    let minTop = Infinity
    let maxRight = -Infinity
    let maxBottom = -Infinity
    let foundCount = 0

    for (const node of nodes) {
      if (!isNonFocusConceptNode(node, focusNodeId.value) && node.type !== 'linking_phrase') {
        continue
      }
      const wrapperEl = hostEl.querySelector(`.vue-flow__node[data-id="${node.id}"]`)
      const targetEl = wrapperEl?.querySelector('.concept-node') ?? wrapperEl
      if (!targetEl) continue
      const r = targetEl.getBoundingClientRect()
      if (r.width < 1 || r.height < 1) continue
      minLeft = Math.min(minLeft, r.left - hostRect.left)
      minTop = Math.min(minTop, r.top - hostRect.top)
      maxRight = Math.max(maxRight, r.right - hostRect.left)
      maxBottom = Math.max(maxBottom, r.bottom - hostRect.top)
      foundCount += 1
    }

    if (foundCount > 0) {
      layout.value = computeHanddrawnClusterCardLayout({
        clusterRect: {
          left: minLeft,
          top: minTop,
          width: maxRight - minLeft,
          height: maxBottom - minTop,
        },
        containerSize,
        cardSize: finaleCardSize,
      })
      return
    }

    // Fallback to the Focus Question box if concept nodes aren't measured yet.
    const focusId =
      focusNodeId.value ?? findConceptMapFocusQuestionNode(diagramStore.data?.nodes)?.id
    const focusEl = focusId
      ? (hostEl.querySelector(`.vue-flow__node[data-id="${focusId}"] .concept-node`) ??
        hostEl.querySelector(`.vue-flow__node[data-id="${focusId}"]`))
      : null
    const focusDomRect = focusEl?.getBoundingClientRect()
    if (focusDomRect && focusDomRect.width >= 1) {
      layout.value = computeHanddrawnClusterCardLayout({
        clusterRect: {
          left: focusDomRect.left - hostRect.left,
          top: focusDomRect.top - hostRect.top,
          width: focusDomRect.width,
          height: focusDomRect.height,
        },
        containerSize,
        cardSize: finaleCardSize,
      })
      return
    }

    layout.value = {
      side: 'left',
      cardLeft: 20,
      cardTop: 18,
      showArrow: false,
      arrowPath: '',
      anchorPoint: { x: 0, y: 0 },
      tipPoint: { x: 0, y: 0 },
      tipAngleDeg: 0,
    }
    return
  }

  if (step.value === 'drag_connect') {
    createNodeTargetRect.value = null
    const conceptId = resolveStep3ConceptNodeId()
    if (!conceptId) {
      dragHandleHighlightRect.value = null
      return
    }

    const wrapperEl = hostEl.querySelector(`.vue-flow__node[data-id="${conceptId}"]`)
    const nodeEl = wrapperEl?.querySelector('.concept-node') ?? wrapperEl
    if (!nodeEl) {
      dragHandleHighlightRect.value = null
      return
    }
    const nodeDomRect = nodeEl.getBoundingClientRect()
    if (nodeDomRect.width < 1) {
      dragHandleHighlightRect.value = null
      return
    }

    const conceptRect: HanddrawnRectMetrics = {
      left: nodeDomRect.left - hostRect.left,
      top: nodeDomRect.top - hostRect.top,
      width: nodeDomRect.width,
      height: nodeDomRect.height,
    }

    // Check if the blue CmapTools-style link handle (≡) above the selected node is currently visible.
    const handleEl = wrapperEl?.querySelector('[data-mg-concept-link-handle]')
    const handleDomRect = handleEl?.getBoundingClientRect()
    const handleRect: HanddrawnRectMetrics | undefined =
      handleDomRect && handleDomRect.width >= 4 && handleDomRect.height >= 4
        ? {
            left: handleDomRect.left - hostRect.left,
            top: handleDomRect.top - hostRect.top,
            width: handleDomRect.width,
            height: handleDomRect.height,
          }
        : undefined

    dragHandleHighlightRect.value = handleRect ?? null
    layout.value = computeHanddrawnPromptLayout({
      nodeRect: conceptRect,
      arrowTargetRect: handleRect,
      containerSize,
      cardSize,
    })
    return
  }

  dragHandleHighlightRect.value = null

  const targetId =
    focusNodeId.value ?? findConceptMapFocusQuestionNode(diagramStore.data?.nodes)?.id
  if (!targetId) return

  const nodeEl =
    hostEl.querySelector(`.vue-flow__node[data-id="${targetId}"] .concept-node`) ??
    hostEl.querySelector(`.vue-flow__node[data-id="${targetId}"]`)
  if (!nodeEl) return

  const nodeDomRect = nodeEl.getBoundingClientRect()
  if (nodeDomRect.width < 1) return

  const focusNodeRect: HanddrawnRectMetrics = {
    left: nodeDomRect.left - hostRect.left,
    top: nodeDomRect.top - hostRect.top,
    width: nodeDomRect.width,
    height: nodeDomRect.height,
  }

  if (step.value === 'create_node') {
    const targetZone = computeHanddrawnCreateNodeTargetRect({
      focusNodeRect,
      containerSize,
    })
    createNodeTargetRect.value = targetZone
    layout.value = computeHanddrawnPromptLayout({
      nodeRect: targetZone,
      containerSize,
      cardSize,
    })
    return
  }

  createNodeTargetRect.value = null
  layout.value = computeHanddrawnPromptLayout({
    nodeRect: focusNodeRect,
    containerSize,
    cardSize,
  })
}

function stopTracking(): void {
  if (rafId) {
    cancelAnimationFrame(rafId)
    rafId = 0
  }
}

function startTracking(): void {
  stopTracking()
  const tick = () => {
    if (!isOpen.value) {
      rafId = 0
      return
    }
    measureAnchor()
    rafId = requestAnimationFrame(tick)
  }
  rafId = requestAnimationFrame(tick)
}

watch(
  [isOpen, step],
  async ([open]) => {
    if (!open) {
      stopTracking()
      layout.value = null
      createNodeTargetRect.value = null
      dragHandleHighlightRect.value = null
      return
    }
    await nextTick()
    measureAnchor()
    startTracking()
  },
  { immediate: true }
)

watch(
  () => diagramStore.type,
  (nextType) => {
    if (isOpen.value && nextType !== 'concept_map') {
      closePrompt()
    }
  }
)

// Drive Step 2 -> Step 3 on first concept creation, and complete Step 3 once two concepts connect.
watch(
  () => [diagramStore.data?.nodes?.length ?? 0, diagramStore.data?.connections?.length ?? 0],
  () => {
    if (!isOpen.value || diagramStore.type !== 'concept_map') return
    const nodes = diagramStore.data?.nodes
    const connections = diagramStore.data?.connections

    if (step.value === 'create_node') {
      if (hasConnectedConceptMapNodes(nodes, connections, focusNodeId.value)) {
        advanceToFreeCreate()
        return
      }
      const createdConcept = findFirstNonFocusConceptNode(nodes, focusNodeId.value)
      if (createdConcept) {
        advanceToDragConnect(createdConcept.id)
      }
      return
    }

    if (step.value === 'drag_connect') {
      if (hasConnectedConceptMapNodes(nodes, connections, focusNodeId.value)) {
        advanceToFreeCreate()
        return
      }
      if (!findFirstNonFocusConceptNode(nodes, focusNodeId.value)) {
        advanceToCreateNode()
      }
    }
  }
)

function handleStep1FocusCompleted(targetId: string, fullText: string, body: string): void {
  diagramStore.setConceptMapFocusQuestion(body)
  const emptyHeading = getConceptMapFocusQuestionEmptyLabel(currentLanguage.value)
  if (
    !diagramStore.title ||
    diagramStore.title === emptyHeading ||
    diagramStore.shouldAutoUpdateTitle()
  ) {
    diagramStore.initTitle(fullText)
  }

  const nodes = diagramStore.data?.nodes
  const connections = diagramStore.data?.connections
  if (hasConnectedConceptMapNodes(nodes, connections, targetId)) {
    advanceToFreeCreate()
    return
  }
  const existingConcept = findFirstNonFocusConceptNode(nodes, targetId)
  if (existingConcept) {
    advanceToDragConnect(existingConcept.id)
    return
  }
  advanceToCreateNode()
}

const unsubTextUpdated = eventBus.on('node:text_updated', ({ nodeId, text }) => {
  if (!isOpen.value || step.value !== 'focus_question' || diagramStore.type !== 'concept_map') {
    return
  }
  const targetId =
    focusNodeId.value ?? findConceptMapFocusQuestionNode(diagramStore.data?.nodes)?.id
  if (!targetId || nodeId !== targetId) return

  const body = stripConceptMapFocusQuestionPrefix(text).trim()
  const uiDefaultSuffix = getConceptMapFocusQuestionSuffix(currentLanguage.value).trim()
  const enDefaultSuffix = getConceptMapFocusQuestionSuffix('en').trim()
  if (!body || body === uiDefaultSuffix || body === enDefaultSuffix) return

  handleStep1FocusCompleted(targetId, text, body)
})

const unsubEditorClosed = eventBus.on('node_editor:closed', ({ nodeId }) => {
  if (!isOpen.value || step.value !== 'focus_question' || diagramStore.type !== 'concept_map') {
    return
  }
  const targetId =
    focusNodeId.value ?? findConceptMapFocusQuestionNode(diagramStore.data?.nodes)?.id
  if (!targetId || nodeId !== targetId) return
  const focusNode = diagramStore.data?.nodes?.find((node) => node.id === targetId)
  const fullText = focusNode?.text ?? ''
  const body = stripConceptMapFocusQuestionPrefix(fullText).trim()
  const uiDefaultSuffix = getConceptMapFocusQuestionSuffix(currentLanguage.value).trim()
  const enDefaultSuffix = getConceptMapFocusQuestionSuffix('en').trim()
  if (!body || body === uiDefaultSuffix || body === enDefaultSuffix) return

  handleStep1FocusCompleted(targetId, fullText, body)
})

onUnmounted(() => {
  stopTracking()
  unsubTextUpdated()
  unsubEditorClosed()
})
</script>

<template>
  <div
    ref="layerRef"
    class="handdrawn-focus-prompt-layer"
  >
    <Transition name="handdrawn-prompt-fade">
      <div
        v-if="isOpen && layout"
        class="handdrawn-focus-prompt-stage"
      >
        <svg
          v-if="layout.showArrow"
          class="handdrawn-focus-connector"
          aria-hidden="true"
          data-testid="handdrawn-focus-prompt-arrow"
        >
          <defs>
            <linearGradient
              id="handdrawn-focus-arrow-grad"
              :x1="layout.anchorPoint.x"
              :y1="layout.anchorPoint.y"
              :x2="layout.tipPoint.x"
              :y2="layout.tipPoint.y"
              gradientUnits="userSpaceOnUse"
            >
              <stop
                offset="0%"
                stop-color="#93a8f4"
                stop-opacity="0.88"
              />
              <stop
                offset="52%"
                stop-color="#4c6ef5"
                stop-opacity="0.96"
              />
              <stop
                offset="100%"
                stop-color="#3B5BDB"
                stop-opacity="1"
              />
            </linearGradient>
          </defs>

          <!-- Soft ambient halo along the sweep -->
          <path
            :d="layout.arrowPath"
            fill="none"
            stroke="#3B5BDB"
            stroke-opacity="0.11"
            stroke-width="6.5"
            stroke-linecap="round"
          />

          <!-- Primary gradient curved connector -->
          <path
            :d="layout.arrowPath"
            fill="none"
            stroke="url(#handdrawn-focus-arrow-grad)"
            stroke-width="2.2"
            stroke-linecap="round"
            class="handdrawn-focus-connector__stem"
          />

          <!-- Subtle luminous sheen flowing toward the target -->
          <path
            :d="layout.arrowPath"
            fill="none"
            stroke="#ffffff"
            stroke-opacity="0.62"
            stroke-width="1.1"
            stroke-linecap="round"
            stroke-dasharray="12 72"
            class="handdrawn-focus-connector__shimmer"
          />

          <!-- Layered connector pin anchored flush on the card border -->
          <circle
            :cx="layout.anchorPoint.x"
            :cy="layout.anchorPoint.y"
            r="7.5"
            fill="#3B5BDB"
            fill-opacity="0.12"
            class="handdrawn-focus-connector__pulse"
          />
          <circle
            :cx="layout.anchorPoint.x"
            :cy="layout.anchorPoint.y"
            r="4.4"
            fill="#ffffff"
            stroke="#c7d5fb"
            stroke-width="1"
          />
          <circle
            :cx="layout.anchorPoint.x"
            :cy="layout.anchorPoint.y"
            r="2.4"
            fill="#3B5BDB"
          />

          <!-- Sculpted stealth dart arrowhead aligned to the exact curve tangent -->
          <g
            :transform="`translate(${layout.tipPoint.x}, ${layout.tipPoint.y}) rotate(${layout.tipAngleDeg})`"
            class="handdrawn-focus-connector__head"
          >
            <path
              d="M -10 -4.8 Q -6.8 0 -10 4.8 L 1.6 0 Z"
              fill="#3B5BDB"
            />
          </g>
        </svg>

        <!-- Step 2: non-blocking double-click hotspot silhouette in open canvas below focus question -->
        <div
          v-if="isCreateNodeStep && createNodeTargetRect"
          class="handdrawn-create-node-target"
          :style="{
            left: `${createNodeTargetRect.left}px`,
            top: `${createNodeTargetRect.top}px`,
            width: `${createNodeTargetRect.width}px`,
            height: `${createNodeTargetRect.height}px`,
          }"
          aria-hidden="true"
          data-testid="handdrawn-create-node-target"
        >
          <span class="handdrawn-create-node-target__ripple" />
          <MousePointerClick class="handdrawn-create-node-target__icon" />
          <span class="handdrawn-create-node-target__label">{{ copy.targetLabel }}</span>
        </div>

        <!-- Step 3: subtle non-blocking halo around the blue drag handle (≡) once the node is selected -->
        <div
          v-if="isDragConnectStep && dragHandleHighlightRect"
          class="handdrawn-drag-handle-ring"
          :style="{
            left: `${dragHandleHighlightRect.left - 6}px`,
            top: `${dragHandleHighlightRect.top - 6}px`,
            width: `${dragHandleHighlightRect.width + 12}px`,
            height: `${dragHandleHighlightRect.height + 12}px`,
          }"
          aria-hidden="true"
          data-testid="handdrawn-drag-handle-ring"
        />

        <aside
          ref="cardRef"
          class="handdrawn-focus-prompt"
          :class="[
            `handdrawn-focus-prompt--${layout.side}`,
            { 'handdrawn-focus-prompt--finale': isFreeCreateStep },
          ]"
          :style="{
            left: `${layout.cardLeft}px`,
            top: `${layout.cardTop}px`,
          }"
          role="status"
          aria-live="polite"
          :data-step="step"
          data-testid="handdrawn-focus-prompt"
        >
          <div class="handdrawn-focus-prompt__header">
            <div class="handdrawn-focus-prompt__heading">
              <span
                class="handdrawn-focus-prompt__badge"
                :class="{ 'handdrawn-focus-prompt__badge--finale': isFreeCreateStep }"
              >
                <Sparkles
                  v-if="isFreeCreateStep"
                  class="h-3.5 w-3.5 shrink-0"
                  aria-hidden="true"
                />
                <GitBranch
                  v-else-if="isDragConnectStep"
                  class="h-3.5 w-3.5 shrink-0"
                  aria-hidden="true"
                />
                <MousePointerClick
                  v-else-if="isCreateNodeStep"
                  class="h-3.5 w-3.5 shrink-0"
                  aria-hidden="true"
                />
                <PenTool
                  v-else
                  class="h-3.5 w-3.5 shrink-0"
                  aria-hidden="true"
                />
                <span>{{ copy.stepBadge }}</span>
              </span>
              <span
                v-if="!isFreeCreateStep"
                class="handdrawn-focus-prompt__title"
                >{{ copy.title }}</span
              >
            </div>
            <button
              type="button"
              class="handdrawn-focus-prompt__close"
              data-testid="handdrawn-focus-prompt-close"
              :aria-label="copy.closeLabel"
              @click="closePrompt"
            >
              <X class="h-4 w-4" />
            </button>
          </div>

          <p
            v-if="isFreeCreateStep"
            class="handdrawn-focus-prompt__finale-title"
          >
            {{ copy.title }}
          </p>
          <p class="handdrawn-focus-prompt__body">
            {{ copy.body }}
          </p>
          <p class="handdrawn-focus-prompt__example">
            {{ copy.hint }}
          </p>

          <div
            v-if="isFreeCreateStep && copy.finishBtn"
            class="handdrawn-focus-prompt__finale-actions"
          >
            <button
              type="button"
              class="handdrawn-focus-prompt__finale-btn"
              data-testid="handdrawn-focus-prompt-finish"
              @click="closePrompt"
            >
              {{ copy.finishBtn }}
            </button>
          </div>
        </aside>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.handdrawn-focus-prompt-layer {
  position: absolute;
  inset: 0;
  z-index: 40;
  pointer-events: none;
  overflow: visible;
}

.handdrawn-focus-prompt-stage {
  position: absolute;
  inset: 0;
  pointer-events: none;
}

.handdrawn-focus-connector {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  overflow: visible;
  pointer-events: none;
}

.handdrawn-focus-connector__stem {
  filter: drop-shadow(0 2px 4px rgba(59, 91, 219, 0.2));
}

.handdrawn-focus-connector__head {
  filter: drop-shadow(0 1.5px 3px rgba(59, 91, 219, 0.3));
}

.handdrawn-focus-connector__shimmer {
  animation: handdrawn-arrow-flow 2.4s linear infinite;
}

.handdrawn-focus-connector__pulse {
  transform-box: fill-box;
  transform-origin: center;
  animation: handdrawn-pin-breathe 2.4s ease-in-out infinite;
}

.handdrawn-create-node-target {
  position: absolute;
  pointer-events: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border-radius: 10px;
  border: 1.5px dashed rgba(74, 114, 212, 0.45);
  background: rgba(233, 238, 250, 0.38);
  color: #3b5bdb;
  box-shadow: 0 2px 10px rgba(59, 91, 219, 0.06);
}

.handdrawn-create-node-target__ripple {
  position: absolute;
  inset: -4px;
  border-radius: 13px;
  border: 1.5px solid rgba(59, 91, 219, 0.28);
  animation: handdrawn-target-ripple 2.2s ease-out infinite;
}

.handdrawn-create-node-target__icon {
  width: 16px;
  height: 16px;
  flex-shrink: 0;
  opacity: 0.9;
}

.handdrawn-create-node-target__label {
  font-size: 13.5px;
  font-weight: 500;
  letter-spacing: 0.01em;
  white-space: nowrap;
}

.handdrawn-drag-handle-ring {
  position: absolute;
  pointer-events: none;
  border-radius: 999px;
  border: 2px solid rgba(59, 91, 219, 0.55);
  background: rgba(59, 91, 219, 0.09);
  box-shadow: 0 0 0 4px rgba(59, 91, 219, 0.08);
  animation: handdrawn-handle-ring-pulse 1.9s ease-in-out infinite;
}

@keyframes handdrawn-arrow-flow {
  from {
    stroke-dashoffset: 84;
  }
  to {
    stroke-dashoffset: 0;
  }
}

@keyframes handdrawn-pin-breathe {
  0%,
  100% {
    opacity: 0.12;
  }
  50% {
    opacity: 0.26;
  }
}

@keyframes handdrawn-target-ripple {
  0% {
    opacity: 0.55;
    transform: scale(0.98);
  }
  70% {
    opacity: 0;
    transform: scale(1.07, 1.18);
  }
  100% {
    opacity: 0;
    transform: scale(1.07, 1.18);
  }
}

@keyframes handdrawn-handle-ring-pulse {
  0%,
  100% {
    opacity: 0.95;
    transform: scale(1);
  }
  50% {
    opacity: 0.55;
    transform: scale(1.16);
  }
}

@media (prefers-reduced-motion: reduce) {
  .handdrawn-focus-connector__shimmer,
  .handdrawn-focus-connector__pulse,
  .handdrawn-create-node-target__ripple,
  .handdrawn-drag-handle-ring {
    animation: none;
  }
}

.handdrawn-focus-prompt {
  position: absolute;
  pointer-events: auto;
  width: 320px;
  max-width: calc(100% - 32px);
  padding: 16px 18px 17px;
  border-radius: 14px;
  border: 1px solid rgba(59, 91, 219, 0.2);
  background: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(10px);
  box-shadow:
    0 10px 28px rgba(59, 91, 219, 0.1),
    0 1px 3px rgba(15, 23, 42, 0.05);
  color: #1e293b;
}

.handdrawn-focus-prompt__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.handdrawn-focus-prompt__heading {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.handdrawn-focus-prompt__badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 9px;
  border-radius: 999px;
  background: rgba(59, 91, 219, 0.1);
  color: #3b5bdb;
  font-size: 12.5px;
  font-weight: 600;
  line-height: 1.35;
  white-space: nowrap;
}

.handdrawn-focus-prompt__title {
  font-size: 16px;
  font-weight: 600;
  color: #0f172a;
  line-height: 1.35;
  white-space: nowrap;
}

.handdrawn-focus-prompt__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: #94a3b8;
  cursor: pointer;
  flex-shrink: 0;
  transition:
    background 0.15s ease,
    color 0.15s ease;
}

.handdrawn-focus-prompt__close:hover {
  background: rgba(15, 23, 42, 0.06);
  color: #0f172a;
}

.handdrawn-focus-prompt__body {
  margin: 0 0 8px;
  font-size: 14.5px;
  line-height: 1.65;
  color: #334155;
}

.handdrawn-focus-prompt__example {
  margin: 0;
  font-size: 13px;
  line-height: 1.5;
  color: #64748b;
}

.handdrawn-focus-prompt--finale {
  width: 368px;
  padding: 18px 20px 19px;
  border-color: rgba(59, 91, 219, 0.24);
  background: linear-gradient(155deg, rgba(255, 255, 255, 0.98) 0%, rgba(244, 247, 255, 0.96) 100%);
  box-shadow:
    0 14px 32px rgba(59, 91, 219, 0.13),
    0 1px 3px rgba(15, 23, 42, 0.05);
}

.handdrawn-focus-prompt__badge--finale {
  background: linear-gradient(135deg, rgba(59, 91, 219, 0.14), rgba(99, 102, 241, 0.16));
  color: #364fc7;
}

.handdrawn-focus-prompt__finale-title {
  margin: 0 0 8px;
  font-size: 17px;
  font-weight: 650;
  color: #0f172a;
  line-height: 1.4;
}

.handdrawn-focus-prompt__finale-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}

.handdrawn-focus-prompt__finale-btn {
  padding: 8px 18px;
  border: none;
  border-radius: 9px;
  background: linear-gradient(135deg, #4263eb 0%, #3b5bdb 100%);
  color: #ffffff;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  box-shadow: 0 3px 10px rgba(59, 91, 219, 0.28);
  transition:
    transform 0.15s ease,
    box-shadow 0.15s ease,
    filter 0.15s ease;
}

.handdrawn-focus-prompt__finale-btn:hover {
  filter: brightness(1.05);
  box-shadow: 0 4px 12px rgba(59, 91, 219, 0.34);
}

.handdrawn-focus-prompt__finale-btn:active {
  transform: translateY(0.5px);
}

.handdrawn-prompt-fade-enter-active,
.handdrawn-prompt-fade-leave-active {
  transition: opacity 0.2s ease;
}

.handdrawn-prompt-fade-enter-from,
.handdrawn-prompt-fade-leave-to {
  opacity: 0;
}
</style>
