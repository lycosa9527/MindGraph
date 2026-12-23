import { beforeEach, describe, expect, it, vi } from 'vitest'

import { executeKittyAgentAction } from '@/composables/kitty/kittyAgentActions'
import { executeWorkbuddyCanvasCommand } from '@/composables/workbuddy/workbuddyCanvasCommands'
import {
  isOfficeEmbedDesktop,
  resetOfficeEmbedForTests,
  syncOfficeEmbedFromSearch,
} from '@/utils/officeEmbed'

const drop = vi.fn(() => true)
const startRandom = vi.fn()
const startFull = vi.fn()
const startSheetFull = vi.fn()
const toggleCollapse = vi.fn()
const removeMindMapNodes = vi.fn(() => 1)
const setFlowMapStructureMode = vi.fn(() => true)
const clearMindMapNodeAdornments = vi.fn(() => 1)

vi.mock('@/composables/mindMap/useDragPractice', () => ({
  dragPracticeBlankIds: { value: ['blank-1'] },
  dragPracticeChips: { value: [{ id: 'c1', nodeId: 'blank-1', text: '光合作用' }] },
  dragPracticeFilledIds: { value: [] },
  dragPracticeDropOnNode: (...args: unknown[]) => drop(...args),
  exitDragPractice: vi.fn(),
  openDragPractice: vi.fn(),
  restartDragPractice: vi.fn(),
  startDragPracticeFromCustomPick: vi.fn(),
  startDragPracticeFromFullBlank: (...args: unknown[]) => startFull(...args),
  startDragPracticeFromRandom: (...args: unknown[]) => startRandom(...args),
  startDragPracticeWithExistingBlanks: vi.fn(),
  toggleDragPracticeBlank: vi.fn(),
}))

vi.mock('@/composables/mindMap/dragPracticeMode', () => ({
  isDragPracticeDiagramLocked: () => false,
}))

vi.mock('@/composables/mindMap/useLearningSheetCustomMode', () => ({
  handleLearningSheetPickNodeClick: vi.fn(),
  useLearningSheetCustomMode: () => ({
    startFullBlankLearningSheet: (...args: unknown[]) => startSheetFull(...args),
    startRandomLearningSheet: vi.fn(),
    activatePick: vi.fn(),
    exitLearningSheet: vi.fn(),
  }),
}))

vi.mock('@/composables/diagram/useDiagramSession', () => ({
  useDiagramSession: () => ({
    type: 'mind_map',
    data: {
      nodes: [
        { id: 'n1', text: '春天' },
        { id: 'smry:s1', text: '概要', type: 'summary' },
      ],
      connections: [],
    },
    selectedNodes: ['n1'],
    isLearningSheet: false,
    learningSheetShowAnswers: true,
    mindMapCanvasMode: 'v2',
    title: '春天',
    effectiveTitle: '春天',
    canPaste: false,
    sessionEditCount: 0,
    isReadonly: false,
    collabSessionActive: false,
    collabIsDiagramOwner: true,
    collabForeignLockedNodeIds: new Set<string>(),
    mindMapEditingNodeId: null,
    mindMapPendingEditNodeId: null,
    selectNodes: vi.fn(),
    addMindMapChild: vi.fn(() => true),
    addMindMapSibling: vi.fn(() => true),
    addMindMapBranch: vi.fn(() => true),
    addNode: vi.fn(),
    updateNode: vi.fn(),
    removeNode: vi.fn(),
    emptyNode: vi.fn(),
    moveMindMapBranch: vi.fn(() => true),
    copySelectedNodes: vi.fn(),
    cutSelectedNodes: vi.fn(),
    pasteClipboardAt: vi.fn(),
    toggleMindMapCollapse: (...args: unknown[]) => toggleCollapse(...args),
    removeMindMapNodes: (...args: unknown[]) => removeMindMapNodes(...args),
    setFlowMapStructureMode: (...args: unknown[]) => setFlowMapStructureMode(...args),
    clearMindMapNodeAdornments: (...args: unknown[]) => clearMindMapNodeAdornments(...args),
    undo: vi.fn(),
    redo: vi.fn(),
    setMindMapStructureMode: vi.fn(),
    toggleFlowMapOrientation: vi.fn(),
    clearNodeStyle: vi.fn(),
    recalculateDiagramLayout: vi.fn(),
    loadDefaultTemplate: vi.fn(),
    setLearningSheetShowAnswers: vi.fn(),
    setMindMapNodeIcon: vi.fn(),
    setMindMapNodeHref: vi.fn(() => true),
    setMindMapNodeImage: vi.fn(() => true),
    insertMindMapSummary: vi.fn(() => true),
    addConnection: vi.fn(() => 'assoc-1'),
    updateConnectionLabel: vi.fn(),
    removeConceptMapConnection: vi.fn(),
    setMindMapBranchNumberingPrefix: vi.fn(),
    setMindMapBranchNumberingNested: vi.fn(),
    applyMindMapAppearance: vi.fn(),
  }),
}))

vi.mock('@/composables/mindMap/useDiagramSourceLock', () => ({
  useDiagramSourceLock: () => ({
    lockedKind: { value: null },
    lockMessage: { value: '' },
    isLocked: () => false,
    notifyLocked: vi.fn(),
  }),
  peekDiagramSourceLock: () => ({
    lockedKind: null,
    lockMessage: '',
    isLocked: () => false,
    notifyLocked: vi.fn(),
  }),
}))

vi.mock('@/stores/savedDiagrams', () => ({
  useSavedDiagramsStore: () => ({ activeDiagramId: 'diag-1' }),
}))

vi.mock('@/composables/canvasToolbar/useCanvasFormatBrush', () => ({
  handleFormatBrush: vi.fn(),
  applyFormatBrushToNode: vi.fn(() => true),
}))

vi.mock('@/composables/canvasToolbar/useMindMapSideToolbarState', () => ({
  useMindMapSideToolbarState: () => ({
    openTool: vi.fn(),
    runOneSentenceGenerate: vi.fn(),
  }),
}))

const notifySuccessKey = vi.fn()
const notifyWarningKey = vi.fn()

vi.mock('@/composables/core/notifications', () => ({
  notify: {
    successKey: (...args: unknown[]) => notifySuccessKey(...args),
    warningKey: (...args: unknown[]) => notifyWarningKey(...args),
    errorKey: vi.fn(),
    infoKey: vi.fn(),
  },
}))

vi.mock('@/composables/kitty/useDiagramWriteLock', () => ({
  isDiagramWriteLocked: () => false,
}))

vi.mock('@/stores/learningAssignmentCanvas', () => ({
  useLearningAssignmentCanvasStore: () => ({
    isHomeworkLocked: false,
    can: () => true,
  }),
}))

describe('workbuddy canvas commands', () => {
  beforeEach(() => {
    drop.mockClear()
    startRandom.mockClear()
    startSheetFull.mockClear()
    toggleCollapse.mockClear()
    removeMindMapNodes.mockClear()
    setFlowMapStructureMode.mockClear()
    clearMindMapNodeAdornments.mockClear()
    notifySuccessKey.mockClear()
    notifyWarningKey.mockClear()
    resetOfficeEmbedForTests()
  })

  it('treats embed=workbuddy as desktop layout', () => {
    expect(syncOfficeEmbedFromSearch('?embed=workbuddy')).toBe('workbuddy')
    expect(isOfficeEmbedDesktop()).toBe(true)
  })

  it('starts random drag practice through the native helper', async () => {
    const result = await executeWorkbuddyCanvasCommand('start_drag_practice', { mode: 'random' })
    expect(result.ok).toBe(true)
    expect(startRandom).toHaveBeenCalled()
  })

  it('drops a spoken chip through dragPracticeDropOnNode', async () => {
    const result = await executeWorkbuddyCanvasCommand('drop_drag_practice_chip', {
      chip: '光合作用',
      blank_id: 'blank-1',
    })
    expect(result.ok).toBe(true)
    expect(drop).toHaveBeenCalledWith('blank-1', '光合作用')
  })

  it('starts a full-blank learning sheet through the native helper', async () => {
    const result = await executeWorkbuddyCanvasCommand('start_learning_sheet', { mode: 'full' })
    expect(result.ok).toBe(true)
    expect(startSheetFull).toHaveBeenCalled()
  })

  it('runs inline recommendations instead of a Kitty no-op', async () => {
    const result = await executeWorkbuddyCanvasCommand('start_inline_recommendations', {
      node_id: 'n1',
    })
    expect(result.ok).toBe(true)
  })

  it('routes Kitty start_inline_recommendations to the WorkBuddy path', () => {
    executeKittyAgentAction('start_inline_recommendations', { node_id: 'n1' })
  })

  it('inserts a mind-map child through the native store path', async () => {
    const result = await executeWorkbuddyCanvasCommand('insert_action', {
      insert: 'child',
      node_id: 'n1',
      text: '叶子',
    })
    expect(result.ok).toBe(true)
  })

  it('returns a live snapshot with capabilities and practice state', async () => {
    const result = await executeWorkbuddyCanvasCommand('read_live', {})
    expect(result.ok).toBe(true)
    expect(result.result?.diagram_type).toBe('mind_map')
    expect(result.result?.practice_locked).toBe(false)
    expect(Array.isArray(result.result?.insert_actions)).toBe(true)
  })

  it('copies format from the selected node', async () => {
    const result = await executeWorkbuddyCanvasCommand('format_painter_copy', { node_id: 'n1' })
    expect(result.ok).toBe(true)
  })

  it('expands only when the branch is collapsed', async () => {
    const result = await executeWorkbuddyCanvasCommand('expand_node', { node_id: 'n1' })
    expect(result.ok).toBe(true)
    expect(toggleCollapse).not.toHaveBeenCalled()
  })

  it('collapses an open branch through the native toggle', async () => {
    const result = await executeWorkbuddyCanvasCommand('collapse_node', { node_id: 'n1' })
    expect(result.ok).toBe(true)
    expect(toggleCollapse).toHaveBeenCalledWith('n1')
  })

  it('deletes a summary node through removeMindMapNodes', async () => {
    const result = await executeWorkbuddyCanvasCommand('delete_summary', { node_id: 'smry:s1' })
    expect(result.ok).toBe(true)
    expect(removeMindMapNodes).toHaveBeenCalledWith(['smry:s1'])
  })

  it('sets flow-map structure through the native store path', async () => {
    const result = await executeWorkbuddyCanvasCommand('set_flow_structure', { mode: 'vertical' })
    expect(result.ok).toBe(true)
    expect(setFlowMapStructureMode).toHaveBeenCalledWith('vertical')
  })

  it('requires confirm before importing a spec', async () => {
    const result = await executeWorkbuddyCanvasCommand('import_spec', {
      spec: { type: 'mind_map', topic: '春天' },
    })
    expect(result.ok).toBe(false)
    expect(result.error).toBe('needs_confirm')
  })

  it('reports a saved clean canvas as not dirty', async () => {
    const result = await executeWorkbuddyCanvasCommand('read_live', {})
    expect(result.result?.dirty).toBe(false)
    expect(result.result?.saved).toBe(true)
    expect(notifySuccessKey).not.toHaveBeenCalled()
  })

  it('toasts when a spoken node cannot be found', async () => {
    const result = await executeWorkbuddyCanvasCommand('delete_node', { node_id: 'missing' })
    expect(result.ok).toBe(false)
    expect(result.error).toBe('node_not_found')
    expect(notifyWarningKey).toHaveBeenCalledWith('canvas.workbuddy.nodeNotFound')
  })

  it('rejects an unknown mind-map structure mode', async () => {
    const result = await executeWorkbuddyCanvasCommand('set_structure', { mode: 'left' })
    expect(result.ok).toBe(false)
    expect(result.error).toBe('invalid_structure')
  })
})
