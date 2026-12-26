import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import {
  DEFAULT_MIND_MAP_RIBBON_TAB,
  MIND_MAP_RIBBON_TABS,
  MIND_MAP_RIBBON_TOOLS_ID,
  isMindMapRibbonTabId,
  mindMapRibbonTabLabelKey,
  resolveLandingMindMapRibbonTab,
} from '@/canvas-ribbon/mindMapRibbonTypes'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

function readSrc(rel: string): string {
  return readFileSync(resolve(root, rel), 'utf8')
}

describe('mind map ribbon chrome (V2 title row + status bar)', () => {
  it('shows File/Edit/Draw/Teaching/Research tabs on the title row', () => {
    const topBar = readSrc('src/components/canvas/CanvasTopBar.vue')
    const tabs = readSrc('src/canvas-ribbon/MindMapRibbonTabs.vue')
    expect(topBar).toContain('<MindMapRibbonTabs')
    expect(topBar).toContain('selectTab')
    expect(topBar).toContain('canvas-top-bar__tools-row--collapsed')
    expect(topBar).toContain('MIND_MAP_RIBBON_TOOLS_ID')
    expect(tabs).toContain('mm-ribbon-tabs--topbar')
    expect(tabs).toContain('mm-ribbon-tabs--collapsed')
    expect(readSrc('src/canvas-ribbon/mindMapRibbonTabs.css')).toContain(
      '.mm-ribbon-tabs--topbar.mm-ribbon-tabs--collapsed .mm-ribbon-tabs__tab {\n  border-radius: 8px;'
    )
    expect(tabs).toContain('role="tablist"')
    expect(tabs).toContain('mindmap-ribbon-tab-')
    expect(MIND_MAP_RIBBON_TOOLS_ID).toBe('mindmap-ribbon-tools')
    expect([...MIND_MAP_RIBBON_TABS]).toEqual([
      'file',
      'edit',
      'ai',
      'teaching',
      'research',
      'advanced',
    ])
    expect(tabs).toContain('advancedLayout')
    expect(tabs).toContain("tab === 'advanced' && !props.advancedLayout")
    expect(DEFAULT_MIND_MAP_RIBBON_TAB).toBe('edit')
    expect(resolveLandingMindMapRibbonTab('file')).toBe('edit')
    expect(resolveLandingMindMapRibbonTab('advanced')).toBe('advanced')
    expect(resolveLandingMindMapRibbonTab('teaching')).toBe('teaching')
    expect(resolveLandingMindMapRibbonTab(null)).toBe('edit')
    expect(readSrc('src/canvas-ribbon/useMindMapRibbonState.ts')).toContain(
      "tab === 'advanced' && !advancedLayoutOn()"
    )
    expect(readSrc('src/components/canvas/CanvasToolbarMindMap.vue')).toContain(
      "ribbonTab === 'advanced' && caps.advancedLayout"
    )
    const advancedToolbar = readSrc('src/components/canvas/CanvasToolbarMindMapAdvanced.vue')
    expect(advancedToolbar).toContain('<ElSlider')
    expect(advancedToolbar).toContain('<ElPopover')
    expect(advancedToolbar).not.toContain('<Minus')
    expect(advancedToolbar).not.toContain('<Plus')
    expect(advancedToolbar.indexOf('mindmap-ribbon-layout-reset')).toBeLessThan(
      advancedToolbar.indexOf('v-for="knob in KNOBS"')
    )
    expect(advancedToolbar).toContain('mm-toolbar-popper--layout')
    expect(advancedToolbar).toContain('canvas.ribbon.layoutBranchWrapHint')
    expect(advancedToolbar).toContain('<I18nTooltip')
    expect(readSrc('src/components/canvas/canvasToolbarMindMapPopper.css')).toContain(
      '.mm-toolbar-popper--layout.el-popper'
    )
    const thinkingAdvanced = readSrc('src/components/canvas/CanvasToolbarThinkingMapAdvanced.vue')
    expect(thinkingAdvanced).toContain('<ElSlider')
    expect(thinkingAdvanced).toContain('thinking-map-ribbon-layout-reset')
    expect(thinkingAdvanced.indexOf('thinking-map-ribbon-layout-reset')).toBeLessThan(
      thinkingAdvanced.indexOf('v-for="knob in knobs"')
    )
    expect(readSrc('src/components/canvas/CanvasToolbarMindMap.vue')).toContain(
      'CanvasToolbarThinkingMapAdvanced'
    )
    expect(isMindMapRibbonTabId('ai')).toBe(true)
    expect(isMindMapRibbonTabId('draw')).toBe(false)
    expect(isMindMapRibbonTabId('learn')).toBe(false)
    expect(isMindMapRibbonTabId('palette')).toBe(false)
    expect(mindMapRibbonTabLabelKey('teaching', 'student')).toBe('canvas.ribbon.tabLearn')
    expect(mindMapRibbonTabLabelKey('teaching', 'teacher')).toBe('canvas.ribbon.tabTeaching')
    expect(mindMapRibbonTabLabelKey('edit', 'student')).toBe('canvas.ribbon.tabEdit')
    expect(tabs).toContain('mindMapRibbonTabLabelKey')
    expect(readSrc('src/canvas-ribbon/MindMapClassroomRemote.vue')).toContain(
      'mindMapRibbonTabLabelKey'
    )
  })

  it('reuses the status-bar translate button for language pick and LLM loading', () => {
    const status = readSrc('src/canvas-ribbon/MindMapStatusBar.vue')
    const picker = readSrc('src/canvas-ribbon/CanvasDiagramTranslateLangPicker.vue')
    const chrome = readSrc('src/canvas-ribbon/mindMapStatusBar.css')
    expect(status).toContain('showCanvasAiFeatures')
    expect(status).toContain('<CanvasLlmMenuDropdown')
    const llmMenu = readSrc('src/canvas-ribbon/CanvasLlmMenuDropdown.vue')
    expect(llmMenu).toContain('mindmap-ribbon-llm-menu')
    expect(llmMenu).toContain('mm-llm-menu__model')
    expect(llmMenu).toContain('<CanvasLlmLogo')
    expect(llmMenu).toContain('border-radius="9999px"')
    expect(llmMenu).not.toContain('mm-llm-menu-btn__model')
    expect(llmMenu).not.toContain('mm-llm-menu__tag')
    expect(chrome).toContain('.mm-llm-menu-popper.el-popper')
    expect(chrome).toContain('border-radius: 9999px')
    expect(chrome).toContain('background: #e8f3ff')
    expect(chrome).toContain('min-width: 0 !important')
    expect(chrome).toContain('var(--swiss-border, #e7e5e4)')
    expect(status).toContain('v-if="showCanvasAiFeatures"')
    expect(status).toContain('<CanvasDiagramTranslateLangPicker v-if="showCanvasAiFeatures"')
    expect(status).not.toContain('mindmap-ribbon-translate-confirm')
    expect(status).not.toContain('mm-llm-translate-btn')
    expect(picker).toContain('<LlmPhaseRing')
    expect(picker).toContain('is-translating')
    expect(picker).toContain('placement="top-end"')
    expect(picker).toContain('mindgraph-lang-switcher-popper')
    expect(picker).toContain('primary-only')
    expect(picker).toContain('getGalleryLanguageMenuRows')
    expect(picker).toContain('armAndStartTranslate')
    expect(picker).toContain('aiBlockedByCollab')
    const chromeActions = readSrc('src/canvas-ribbon/useMindMapRibbonChromeActions.ts')
    expect(chromeActions).toContain('useCanvasLlmMenu')
    const canvasLlmMenu = readSrc('src/composables/llm/useCanvasLlmMenu.ts')
    expect(canvasLlmMenu).toContain('canvasMenuModelLabel')
    expect(canvasLlmMenu).toContain('leaveTranslatePreview')
    expect(canvasLlmMenu).toContain('selectCanvasLlmModel(model)')
    const mobile = readSrc('src/pages/mobile/MobileCanvasPage.vue')
    expect(mobile).toContain('test-id="mobile-canvas-llm-menu"')
    expect(mobile).toContain('<CanvasLlmMenuDropdown')
    expect(mobile).not.toContain('AIModelSelector')
    expect(mobile).not.toContain('showModelDrawer')
    expect(chrome).toContain('.mm-status__translate-btn.is-translating')
    const toolbarApps = readSrc('src/composables/canvasToolbar/useCanvasToolbarApps.ts')
    expect(toolbarApps).not.toContain('moreApps')
    expect(toolbarApps).not.toContain('handleMoreAppItem')
    const page = readSrc('src/pages/CanvasPage.vue')
    expect(page).not.toContain('CanvasBottomAiCluster')
    expect(page).not.toContain('bottom-bar-cluster')
    expect(page).toContain('<MindMapStatusBar')
  })

  it('shortens the status bar when the row does not fit', () => {
    const status = readSrc('src/canvas-ribbon/MindMapStatusBar.vue')
    const css = readSrc('src/canvas-ribbon/mindMapStatusBar.css')
    const ai = readSrc('src/components/canvas/CanvasToolbarMindMapAiGenerate.vue')
    expect(status).toContain('statusBarUsedWidth')
    expect(status).toContain('nextLabelCollapse')
    expect(status).toContain(':short="tight"')
    expect(status).toContain(':compact="tight"')
    expect(status).toContain(':icon-only="tight"')
    expect(status).toContain('v-if="!tight"')
    expect(status).not.toContain('mm-status--tight')
    expect(status).not.toContain('data-status-density')
    expect(css).not.toContain('.mm-status--tight')
    expect(css).toContain('.mm-status__left {\n  flex: 0 0 auto;')
    expect(ai).toContain('canvas.toolbar.aiGenerateShort')
    expect(ai).toContain('short?: boolean')
    expect(ai).not.toContain('compact')
  })

  it('puts zoom on the status bar', () => {
    const status = readSrc('src/canvas-ribbon/MindMapStatusBar.vue')
    const css = readSrc('src/canvas-ribbon/mindMapRibbon.css')
    const chrome = readSrc('src/canvas-ribbon/mindMapStatusBar.css')
    expect(status).toContain('data-testid="mindmap-ribbon-zoom-out"')
    expect(status).toContain('data-testid="mindmap-ribbon-zoom-in"')
    expect(status).toContain('data-testid="mindmap-ribbon-zoom-percent"')
    expect(status).toContain('data-testid="mindmap-ribbon-fit-view"')
    expect(status).toContain('<CanvasMindMapGestureGuide')
    expect(status).toContain('data-testid="mindmap-ribbon-floating-toolbar"')
    expect(status).toContain('data-testid="mindmap-ribbon-hand-tool"')
    expect(status).toContain('canvas.zoomControls.hand')
    expect(status).toContain('actions.toggleHand(!props.handToolActive)')
    expect(status).not.toContain('mindmap-ribbon-virtual-keyboard')
    expect(status).not.toContain('toggleVirtualKeyboard')
    const keyboard = readSrc('src/components/canvas/CanvasVirtualKeyboardPanel.vue')
    expect(keyboard).not.toContain('MindGraphLanguageSwitcher')
    expect(chrome).toMatch(/\.mm-status\s*\{[\s\S]*?display:\s*flex/)
    expect(chrome).toContain('flex-wrap: nowrap')
    expect(chrome).toContain('min-height: 40px')
    expect(chrome).toMatch(/\.mm-status\s*\{[\s\S]*?height:\s*auto/)
    expect(css).toContain('.mm-status__zoom-btn')
    expect(css).toMatch(/\.mm-status__zoom-btn\s*\{[\s\S]*?height:\s*28px/)
  })

  it('does not persist ribbon height or tab in browser storage', () => {
    const state = readSrc('src/canvas-ribbon/useMindMapRibbonState.ts')
    expect(state).toContain('/api/auth/diagram-preferences')
    expect(state).toContain('v3_ribbon_classic')
    expect(state).toContain('v3_ribbon_tab')
    expect(state).not.toContain('localStorage')
    expect(state).not.toContain('sessionStorage')
  })

  it('puts speech mode on the teaching tab beside presentation mode', () => {
    const mmToolbar = readSrc('src/components/canvas/CanvasToolbarMindMap.vue')
    const teachingTab = mmToolbar.slice(
      mmToolbar.indexOf("ribbonTab === 'teaching'"),
      mmToolbar.indexOf("ribbonTab === 'ai'")
    )
    const presentation = teachingTab.indexOf('ribbon.startPresentation')
    const speech = teachingTab.indexOf('ribbon.startSpeechMode')
    expect(presentation).toBeGreaterThan(-1)
    expect(speech).toBeGreaterThan(presentation)
    expect(teachingTab).toContain('canvas.mindMapPresentationToolbar.slides')
    expect(teachingTab).toContain('v-if="caps.nodeCarousel"')
    expect(teachingTab).toContain('data-testid="mindmap-ribbon-speech-mode"')
    const page = readSrc('src/pages/CanvasPage.vue')
    const overlayExit = page.indexOf('<MindMapSlideOverlay')
    const overlayBlock = page.slice(overlayExit, page.indexOf('CanvasChrome', overlayExit))
    expect(overlayBlock).toContain('@exit="handleMindMapPresentationExit"')
    expect(overlayBlock).not.toContain('exitSlideShow()')
    expect(page).not.toContain('onExitSlides')
    const slides = readSrc('src/composables/mindMap/useMindMapSlidePresentation.ts')
    expect(slides).toContain('options.onExitPresentation()')
    expect(slides).not.toContain('onExitSlides')
    const overlay = readSrc('src/components/canvas/MindMapSlideOverlay.vue')
    expect(overlay).toContain('canvas.mindMapPresentationToolbar.exit')
  })

  it('reuses one three-source import menu on the File and Draw tabs', () => {
    const mmToolbar = readSrc('src/components/canvas/CanvasToolbarMindMap.vue')
    const importMenu = readSrc('src/components/canvas/CanvasImportExistingDiagram.vue')
    const importApi = readSrc('src/composables/editor/useDiagramImport.ts')
    const fileTab = mmToolbar.slice(
      mmToolbar.indexOf('template v-if="ribbonTab === \'file\'"'),
      mmToolbar.indexOf("ribbonTab === 'teaching'")
    )
    const aiTab = mmToolbar.slice(
      mmToolbar.indexOf("ribbonTab === 'ai'"),
      mmToolbar.indexOf("ribbonTab === 'research'")
    )
    expect(fileTab).toContain('<CanvasImportExistingDiagram')
    expect(fileTab).not.toContain('label-key="canvas.toolbar.import"')
    expect(aiTab).toContain('<CanvasImportExistingDiagram')
    expect(aiTab).not.toContain('label-key="canvas.toolbar.import"')
    expect(mmToolbar).not.toContain('canvas.toolbar.importMg')
    expect(mmToolbar).not.toContain('handleImportMgCommand')
    expect(importMenu).not.toContain('labelKey')
    expect(importMenu).toContain('canvas.toolbar.importExisting')
    expect(importMenu).toContain('canvas.toolbar.importExistingHanddrawn')
    expect(importMenu).toContain('canvas.toolbar.importExistingMg')
    expect(importMenu).toContain('canvas.toolbar.importExistingOther')
    expect(mmToolbar).toContain('<HanddrawnImportManualDialog')
    expect(readSrc('src/components/canvas/HanddrawnImportManualDialog.vue')).toContain(
      '<SwissGlassDialog'
    )
    expect(importApi).toContain("const MG_FILE_IMPORT: readonly DiagramImportExtension[] = ['mg']")
    expect(importApi).toContain('canvas.import.invalidMgFile')
    expect(importApi).toContain('triggerMgImportInPlace')
    expect(importApi).toContain('triggerOtherSoftwareImportInPlace')
    expect(importApi).toContain("'cmap'")
    expect(importApi).toContain('application/pdf')
    expect(importApi).toContain('prepareHanddrawnImportFile')
  })

  it('puts share-to-seminar on the research tab', () => {
    const mmToolbar = readSrc('src/components/canvas/CanvasToolbarMindMap.vue')
    const teachingTab = mmToolbar.slice(
      mmToolbar.indexOf("ribbonTab === 'teaching'"),
      mmToolbar.indexOf("ribbonTab === 'ai'")
    )
    const researchTab = mmToolbar.slice(mmToolbar.indexOf("ribbonTab === 'research'"))
    expect(teachingTab).not.toContain('canvas.ribbon.shareToSeminar')
    expect(researchTab).toContain('canvas.ribbon.shareToSeminar')
    expect(researchTab).toContain('openShareToSeminar')
    expect(researchTab.indexOf('canvas.ribbon.teachStudents')).toBeGreaterThan(-1)
    expect(researchTab.indexOf('teachStudents')).toBeLessThan(researchTab.indexOf('toggleMindmate'))
  })

  it('puts collaborative drawing on the title row as a global control', () => {
    const topBar = readSrc('src/components/canvas/CanvasTopBar.vue')
    const mmToolbar = readSrc('src/components/canvas/CanvasToolbarMindMap.vue')
    expect(topBar).toContain('canvas-top-bar__global')
    expect(topBar).toContain('<CanvasOnlineCollabMenu')
    expect(mmToolbar).not.toContain("openCollab('organization')")
  })

  it('puts version history on the File tab and lets Save record a snapshot', () => {
    const mmToolbar = readSrc('src/components/canvas/CanvasToolbarMindMap.vue')
    const history = readSrc('src/components/canvas/CanvasToolbarMindMapHistoryVersions.vue')
    const fileTab = mmToolbar.slice(
      mmToolbar.indexOf('template v-if="ribbonTab === \'file\'"'),
      mmToolbar.indexOf("ribbonTab === 'teaching'")
    )
    const researchTab = mmToolbar.slice(mmToolbar.indexOf("ribbonTab === 'research'"))
    expect(fileTab).toContain('data-testid="mindmap-ribbon-save-now"')
    expect(fileTab).toContain('ribbon.requestSave()')
    expect(fileTab).toContain('<CanvasToolbarMindMapSave')
    expect(fileTab).toContain('<CanvasToolbarMindMapHistoryVersions')
    expect(fileTab.indexOf('<CanvasToolbarMindMapSave')).toBeLessThan(
      fileTab.indexOf('data-testid="mindmap-ribbon-save-now"')
    )
    expect(fileTab.indexOf('data-testid="mindmap-ribbon-save-now"')).toBeLessThan(
      fileTab.indexOf('<CanvasToolbarMindMapHistoryVersions')
    )
    const saveControl = readSrc('src/components/canvas/CanvasToolbarMindMapSave.vue')
    expect(saveControl).toContain('ribbon.requestSave(folderId)')
    expect(saveControl).toContain('canvas.ribbon.saveToLibrary')
    expect(saveControl).toContain('canvas.ribbon.saveToFolder')
    expect(saveControl).toContain('mindmap-ribbon-save-to-library')
    expect(saveControl).toContain('mindmap-ribbon-save-menu')
    expect(saveControl).toContain('FolderPlus')
    expect(saveControl).toContain('editor.saveNeedsLogin')
    expect(saveControl).toContain('common.loading')
    expect(saveControl).not.toContain('mindmap-ribbon-save-now')
    expect(saveControl).not.toContain('common.save')
    expect(researchTab).not.toContain('<CanvasToolbarMindMapHistoryVersions')
    expect(history).toContain('canvas.ribbon.historyVersions')
    expect(history).toContain('canvas.ribbon.historyBackToLatest')
    expect(history).toContain('v-if="!isCurrentActive"')
    expect(history).not.toContain('mindmap-history-versions-camera')
    expect(history).not.toContain('requestSnapshot')
    expect(history).not.toContain('historyTakeSnapshot')
    expect(history).toContain('restoreCurrentVersion')
    expect(history).toContain('snapshotsNewestFirst')
    expect(history).toContain('mm-toolbar-popper--history')
    expect(history).toContain('canMutateDiagramSnapshots')
    expect(history).toContain('role="menu"')
    expect(history).not.toContain('role="button"')
    expect(readSrc('src/components/canvas/canvasToolbarMindMap.css')).not.toContain(
      'mm-history-versions__camera'
    )
    expect(readSrc('src/components/canvas/canvasToolbarMindMapPopper.css')).toContain(
      '.mm-toolbar-popper--history.el-popper'
    )
    const shortcuts = readSrc('src/composables/canvasPage/useCanvasPageEditorShortcuts.ts')
    const saveFeedback = readSrc('src/composables/editor/diagramSaveFeedback.ts')
    const mobileToolbar = readSrc('src/composables/mobile/useMobileCanvasToolbar.ts')
    const mobilePage = readSrc('src/pages/mobile/MobileCanvasPage.vue')
    const mobileLayout = readSrc('src/layouts/MobileLayout.vue')
    const ribbonActions = readSrc('src/canvas-ribbon/useMindMapRibbonActions.ts')
    const topBar = readSrc('src/components/canvas/CanvasTopBar.vue')
    expect(shortcuts).toContain('recordManualSaveSnapshot(result)')
    expect(shortcuts).not.toContain('recordHistory')
    expect(saveFeedback).toContain("eventBus.emit('snapshot:requested', { silent: true })")
    expect(mobileToolbar).toContain('recordManualSaveSnapshot(result)')
    expect(mobileToolbar).toContain('forcePersist: true')
    expect(mobilePage).toContain('useDiagramSnapshotCapture')
    expect(mobilePage).toContain('bindMobileCanvasHeaderSave')
    expect(mobileLayout).toContain('requestMobileCanvasHeaderSave')
    expect(mobileLayout).toContain('canvas.topBar.autoSaveTitleSaveVersion')
    expect(ribbonActions).not.toContain('function requestSnapshot')
    const page = readSrc('src/pages/CanvasPage.vue')
    expect(page).toContain('@save-requested="() => handleSaveKey()"')
    expect(page).not.toContain('recordHistory')
    expect(topBar).toContain('requestManualSaveSnapshot()')
    expect(topBar).toContain('canvas.topBar.autoSaveTitleSaveVersion')
    const autoSave = readSrc('src/composables/editor/useDiagramAutoSave.ts')
    expect(autoSave).not.toContain('snapshot:requested')
    const library = readSrc('src/composables/canvasPage/useCanvasPageLibrarySnapshots.ts')
    expect(library).not.toContain('snapshot:requested')
    expect(library).toContain('isCanvasAheadOfLastSave')
    expect(library).toContain('setSuppressFromLibrary')
    expect(library).toContain('shouldPersistBeforeVersionJump')
    expect(library).toContain('handleRestoreCurrentVersion')
    expect(library).toContain('persistCanvasBeforeVersionJump')
  })

  it('sits the live collab session bar flush against the mind-map toolbar', () => {
    const topBar = readSrc('src/components/canvas/CanvasTopBar.vue')
    expect(topBar).toContain('canvas-top-bar--collab-flush')
    expect(topBar).toContain('Boolean(workshopCode)')
    expect(topBar).toMatch(
      /\.canvas-top-bar--mindmap\.canvas-top-bar--collab-flush\s*\{[\s\S]*?padding-bottom:\s*0/
    )
  })

  it('keeps the session banner school-safe and does not duplicate reconnect chrome', () => {
    const overlay = readSrc('src/components/canvas/CanvasCollabOverlay.vue')
    const rail = readSrc('src/components/canvas/CollabUserRail.vue')
    expect(overlay).toContain("workshopVisibility === 'network'")
    expect(overlay).toContain('data-collab-session-banner')
    expect(overlay).toContain('!props.workshopCode && isReconnecting')
    expect(overlay).not.toContain('isCollabGuest')
    expect(rail).toContain('useCanvasChromeBottomOffset')
    expect(rail).not.toContain('top: 56px')
  })

  it('drops filename, save, and collab and shows text-only tabs when the title row is tight', () => {
    const topBar = readSrc('src/components/canvas/CanvasTopBar.vue')
    const tabs = readSrc('src/canvas-ribbon/MindMapRibbonTabs.vue')
    const css = readSrc('src/canvas-ribbon/mindMapRibbonTabs.css')
    expect(topBar).toContain('useCanvasTitleRowFit')
    expect(topBar).toContain('v-show="!titleRowTight"')
    expect(topBar).toContain(':text-only="titleRowTight"')
    expect(topBar).toContain(':short-labels="titleRowShortLabels"')
    expect(topBar).toContain('canvas-top-bar__title-row--tight')
    expect(tabs).toContain('mm-ribbon-tabs--text-only')
    expect(tabs).toContain('v-if="!textOnly"')
    expect(css).toContain('.mm-ribbon-tabs--text-only.mm-ribbon-tabs--topbar .mm-ribbon-tabs__tab')
  })

  it('uses V2 chrome on CanvasPage and keeps the V2 diagram shell', () => {
    const page = readSrc('src/pages/CanvasPage.vue')
    const router = readSrc('src/components/diagram/MindMapCanvasRouter.vue')
    expect(page).not.toContain('V3TopToolbar')
    expect(page).not.toContain('V3PropertyPanel')
    expect(page).not.toContain('useMindMapV3')
    expect(page).toContain('useMindMapV2Chrome')
    expect(page).toContain('<MindMapStatusBar')
    expect(page).toContain('<MindMapClassroomRemote')
    expect(page).toContain('v-if="isMindMapRibbonFamily && showBottomBar"')
    expect(page).toContain('isMindMapRibbonFamily')
    expect(router).toContain('MindMapV2Canvas')
    expect(router).toContain(':key="\'mindmap-v2\'"')
    expect(router).not.toContain('MindMapLegacyCanvas')
    expect(router).not.toContain('MindMapV3Canvas')
  })
})
