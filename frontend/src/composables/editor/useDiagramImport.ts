/**
 * useDiagramImport - Import `.mg`, `.cmap`, XMind / MindManager / iMindMap / FreeMind / EdrawMind, or a hand-drawn photo / PDF.
 * Loads the parsed spec onto the current canvas.
 */
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  VALID_DIAGRAM_TYPES,
  diagramTypeToChineseMap,
} from '@/composables/canvasPage/diagramTypeMaps'
import { resolveDiagramTypeFromQuery } from '@/composables/canvasPage/newCanvasBootstrap'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { prepareHanddrawnImportFile } from '@/composables/editor/prepareHanddrawnImportFile'
import { processConversationImageUpload } from '@/composables/kitty/processConversationImageUpload'
import { useDiagramStore } from '@/stores/diagram'
import { useLLMResultsStore } from '@/stores/llmResults'
import { splitSavedLlmResultsFromSpec } from '@/stores/llmResultsPersist'
import { useUIStore } from '@/stores/ui'
import type { DiagramType } from '@/types'
import { CMAP_PARSE_FAILED, decodeCmapToConceptMapSpec } from '@/utils/cmapImport'
import {
  type HanddrawnManualDraft,
  draftFromSpec,
  specFromDraft,
} from '@/utils/handdrawnImportManual'
import { MG_FILE_NOT_ENCRYPTED, decodeMgFileToJsonText } from '@/utils/mgInterchange'
import {
  MINDMAP_FILE_PARSE_FAILED,
  decodeMindMapInterchangeToSpec,
  isMindMapInterchangeExtension,
} from '@/utils/mindMapFileImport'
import { mergeMindMapPresentationExtrasIntoSpec } from '@/utils/mindMapLiveSpecExtras'

const HANDDRAWN_FILE_ACCEPT =
  'image/jpeg,image/png,image/webp,application/pdf,.jpg,.jpeg,.png,.webp,.pdf'
/** Shared so the confirm dialog and every import button see the same draft. */
const handdrawnImportBusy = ref(false)
const handdrawnManual = ref<HanddrawnManualDraft | null>(null)

export type DiagramImportExtension =
  'mg' | 'cmap' | 'xmind' | 'mmap' | 'xmmap' | 'imx' | 'mm' | 'emmx'

const MG_FILE_IMPORT: readonly DiagramImportExtension[] = ['mg']
const OTHER_SOFTWARE_MIND_MAP_IMPORT: readonly DiagramImportExtension[] = [
  'xmind',
  'mmap',
  'xmmap',
  'imx',
  'mm',
  'emmx',
]
const OTHER_SOFTWARE_CONCEPT_MAP_IMPORT: readonly DiagramImportExtension[] = [
  'cmap',
  'xmind',
  'mmap',
  'xmmap',
  'imx',
  'mm',
  'emmx',
]
const MIND_MAP_FILE_IMPORT: readonly DiagramImportExtension[] = [
  'mg',
  ...OTHER_SOFTWARE_MIND_MAP_IMPORT,
]
const CONCEPT_MAP_IMPORT: readonly DiagramImportExtension[] = [
  'mg',
  ...OTHER_SOFTWARE_CONCEPT_MAP_IMPORT,
]

function extensionsToAcceptAttr(extensions: readonly DiagramImportExtension[]): string {
  return extensions.map((ext) => `.${ext}`).join(',')
}

function invalidImportFileKey(allowedExtensions: readonly DiagramImportExtension[]): string {
  if (allowedExtensions.length === 1 && allowedExtensions[0] === 'mg') {
    return 'canvas.import.invalidMgFile'
  }
  return 'canvas.import.invalidFile'
}

function importExtension(fileName: string): DiagramImportExtension | null {
  const lowerName = fileName.toLowerCase()
  const known: readonly DiagramImportExtension[] = [
    'xmind',
    'emmx',
    'cmap',
    'xmmap',
    'mmap',
    'imx',
    'mm',
    'mg',
  ]
  for (const ext of known) {
    if (lowerName.endsWith(`.${ext}`)) return ext
  }
  return null
}

function isValidMindGraphEncryptedExport(obj: unknown): obj is Record<string, unknown> {
  if (!obj || typeof obj !== 'object') return false
  const spec = obj as Record<string, unknown>
  const type = spec.type as DiagramType | undefined
  if (!type || !VALID_DIAGRAM_TYPES.includes(type)) return false
  if (!Array.isArray(spec.nodes) || !Array.isArray(spec.connections)) return false
  if (spec.nodes.length === 0) return false
  return true
}

/** Saved `.mg` JSON OR `.cmap` concept-map template (`topic` / `concepts` / `relationships`). */
function isValidImportedDiagramSpec(obj: unknown): obj is Record<string, unknown> {
  if (!obj || typeof obj !== 'object') return false
  const spec = obj as Record<string, unknown>
  const type = spec.type as DiagramType | undefined
  if (!type || !VALID_DIAGRAM_TYPES.includes(type)) return false
  if (type === 'concept_map') {
    const units = spec.concept_units
    const unitsOk =
      Array.isArray(units) &&
      units.length > 0 &&
      units.every(
        (u: unknown) =>
          u !== null &&
          typeof u === 'object' &&
          typeof (u as { id?: unknown }).id === 'string' &&
          typeof (u as { label?: unknown }).label === 'string'
      )
    const relationshipsOk = Array.isArray(spec.relationships)
    const topicOk = typeof spec.topic === 'string' && spec.topic.length > 0
    if (unitsOk && relationshipsOk && topicOk) {
      return true
    }
    const conceptsOkLegacy = Array.isArray(spec.concepts) && spec.concepts.length > 0
    if (conceptsOkLegacy && relationshipsOk && topicOk) {
      return true
    }
    return false
  }
  if ((type === 'mind_map' || type === 'mindmap') && isImportedMindMapTree(spec)) {
    return true
  }
  return isValidMindGraphEncryptedExport(obj)
}

/** Imported mind-map tree: topic plus branch lists, laid out on load. */
function isImportedMindMapTree(spec: Record<string, unknown>): boolean {
  if (typeof spec.topic !== 'string' || spec.topic.trim().length === 0) return false
  const buckets = [spec.children, spec.leftBranches, spec.rightBranches]
  if (!buckets.some((bucket) => Array.isArray(bucket))) return false
  return buckets.every((bucket) => bucket === undefined || Array.isArray(bucket))
}

/** Load an imported spec. Model slots stay in the model menu, not on the canvas body. */
export function loadImportedDiagramSpec(spec: Record<string, unknown>): boolean {
  const diagramType = spec.type as DiagramType
  const { specForLoad, saved } = splitSavedLlmResultsFromSpec(spec)
  const loaded = useDiagramStore().loadFromSpec(specForLoad, diagramType)
  if (!loaded) return false
  const llmResultsStore = useLLMResultsStore()
  if (saved) {
    llmResultsStore.restoreFromSaved(saved, diagramType, specForLoad)
  } else {
    llmResultsStore.clearCache()
  }
  return true
}

function syncImportedDiagramChrome(
  diagramType: DiagramType,
  route: ReturnType<typeof useRoute>,
  router: ReturnType<typeof useRouter>
): void {
  const chineseName = diagramTypeToChineseMap[diagramType]
  if (chineseName) {
    useUIStore().setSelectedChartType(chineseName)
  }
  if (resolveDiagramTypeFromQuery(route.query) === diagramType) return
  const nextQuery = { ...route.query, type: diagramType }
  void router.replace({ path: route.path, query: nextQuery }).catch(() => undefined)
}

export function useDiagramImport() {
  const notify = useNotifications()
  const { promptLanguage } = useLanguage()
  const route = useRoute()
  const router = useRouter()

  async function parseImportFile(
    file: File,
    allowedExtensions: readonly DiagramImportExtension[]
  ): Promise<Record<string, unknown> | null> {
    const invalidKey = invalidImportFileKey(allowedExtensions)
    const extension = importExtension(file.name)
    if (!extension || !allowedExtensions.includes(extension)) {
      notify.errorKey(invalidKey)
      return null
    }
    try {
      const buffer = await file.arrayBuffer()
      if (extension === 'cmap') {
        const spec = decodeCmapToConceptMapSpec(buffer)
        if (!isValidImportedDiagramSpec(spec)) {
          notify.errorKey(invalidKey)
          return null
        }
        const cmapHintsRaw = spec._import_hints
        if (Array.isArray(cmapHintsRaw)) {
          cmapHintsRaw.forEach((hintKey) => {
            if (typeof hintKey === 'string') {
              notify.infoKey(hintKey)
            }
          })
        }
        return spec
      }
      if (isMindMapInterchangeExtension(extension)) {
        const spec = decodeMindMapInterchangeToSpec(extension, buffer, file.name)
        if (!isValidImportedDiagramSpec(spec)) {
          notify.errorKey(invalidKey)
          return null
        }
        return spec
      }
      const text = await decodeMgFileToJsonText(buffer)
      const parsed = JSON.parse(text) as unknown
      if (!isValidImportedDiagramSpec(parsed)) {
        notify.errorKey(invalidKey)
        return null
      }
      return parsed as Record<string, unknown>
    } catch (error) {
      console.error('Import failed:', error)
      if (error instanceof Error) {
        if (
          error.message === MG_FILE_NOT_ENCRYPTED ||
          error.message === CMAP_PARSE_FAILED ||
          error.message === MINDMAP_FILE_PARSE_FAILED
        ) {
          notify.errorKey(invalidKey)
          return null
        }
      }
      notify.errorKey('canvas.import.parseError')
      return null
    }
  }

  /** Import on the canvas page without navigation (toolbar). */
  function triggerImportInPlace(
    allowedExtensions: readonly DiagramImportExtension[] = MIND_MAP_FILE_IMPORT
  ): void {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = extensionsToAcceptAttr(allowedExtensions)
    input.onchange = async () => {
      const file = input.files?.[0]
      if (!file) return
      const spec = await parseImportFile(file, allowedExtensions)
      if (!spec) return
      if (loadImportedDiagramSpec(spec)) {
        const importedType = spec.type as DiagramType
        if (VALID_DIAGRAM_TYPES.includes(importedType)) {
          syncImportedDiagramChrome(importedType, route, router)
        }
        notify.successKey('canvas.toolbar.importSuccess')
      } else {
        notify.errorKey('canvas.import.parseError')
      }
    }
    input.click()
  }

  function triggerConceptMapImportInPlace(): void {
    triggerImportInPlace(CONCEPT_MAP_IMPORT)
  }

  function triggerMgImportInPlace(): void {
    triggerImportInPlace(MG_FILE_IMPORT)
  }

  function triggerOtherSoftwareImportInPlace(conceptMap = false): void {
    triggerImportInPlace(
      conceptMap ? OTHER_SOFTWARE_CONCEPT_MAP_IMPORT : OTHER_SOFTWARE_MIND_MAP_IMPORT
    )
  }

  /**
   * Hand-drawn / photographed mind map → vision rebuild → editable canvas.
   * Canvas-only: no library save or Document Summary required.
   */
  async function importHanddrawnFile(file: File): Promise<boolean> {
    const prepared = prepareHanddrawnImportFile(file)
    if (!prepared.ok) {
      if (prepared.reason === 'invalid_type') {
        notify.errorKey('canvas.toolbar.importHanddrawnInvalidType')
      } else if (prepared.reason === 'too_large') {
        notify.errorKey('canvas.toolbar.importHanddrawnTooLarge')
      }
      return false
    }

    if (handdrawnImportBusy.value) return false
    handdrawnImportBusy.value = true
    notify.infoKey('canvas.toolbar.importHanddrawnProgress')

    try {
      const result = await processConversationImageUpload({
        file: prepared.file,
        language: promptLanguage.value,
        applyToLibrary: false,
        canvasReview: true,
      })

      const diagramType = result.diagramType || (result.mode === 'handdrawn' ? 'mindmap' : '')
      if ((result.mode === 'review' || result.mode === 'handdrawn') && result.spec && diagramType) {
        const draft = draftFromSpec(diagramType, result.spec)
        if (!draft) {
          notify.errorKey('canvas.toolbar.importHanddrawnFailed')
          return false
        }
        handdrawnManual.value = draft
        return true
      }

      notify.infoKey('canvas.toolbar.importHanddrawnNotDetected')
      return false
    } catch (error) {
      console.error('Hand-drawn import failed:', error)
      const message = error instanceof Error ? error.message : ''
      if (/no hand-drawn mind map detected/i.test(message)) {
        notify.infoKey('canvas.toolbar.importHanddrawnNotDetected')
      } else if (/unauthorized|QWEN_API_KEY|DashScope/i.test(message)) {
        notify.errorKey('canvas.toolbar.importHanddrawnApiUnauthorized')
      } else if (/invalid pdf|pdf has no pages|unsupported image type/i.test(message)) {
        notify.errorKey('canvas.toolbar.importHanddrawnInvalidType')
      } else if (/image too large/i.test(message)) {
        notify.errorKey('canvas.toolbar.importHanddrawnTooLarge')
      } else if (message && message !== 'Image processing failed') {
        notify.error(message)
      } else {
        notify.errorKey('canvas.toolbar.importHanddrawnFailed')
      }
      return false
    } finally {
      handdrawnImportBusy.value = false
    }
  }

  function confirmHanddrawnManual(): void {
    const draft = handdrawnManual.value
    if (!draft) return
    const spec = specFromDraft(draft)
    if (!spec) {
      notify.errorKey('canvas.toolbar.importHanddrawnManualEmpty')
      return
    }
    const diagramStore = useDiagramStore()
    const payload =
      draft.diagramType === 'mindmap'
        ? mergeMindMapPresentationExtrasIntoSpec(
            spec,
            diagramStore.data as Record<string, unknown> | null
          )
        : spec
    const loaded = diagramStore.loadFromSpec(payload, draft.diagramType)
    if (!loaded) {
      notify.errorKey('canvas.toolbar.importHanddrawnFailed')
      return
    }
    useLLMResultsStore().reset()
    syncImportedDiagramChrome(draft.diagramType, route, router)
    handdrawnManual.value = null
    notify.successKey('canvas.toolbar.importHanddrawnSuccess')
  }

  function cancelHanddrawnManual(): void {
    handdrawnManual.value = null
  }

  function triggerHanddrawnImportInPlace(): void {
    if (handdrawnImportBusy.value) return
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = HANDDRAWN_FILE_ACCEPT
    input.onchange = () => {
      const file = input.files?.[0]
      if (!file) return
      void importHanddrawnFile(file)
    }
    input.click()
  }

  return {
    handdrawnImportBusy,
    handdrawnManual,
    confirmHanddrawnManual,
    cancelHanddrawnManual,
    triggerImportInPlace,
    triggerConceptMapImportInPlace,
    triggerMgImportInPlace,
    triggerOtherSoftwareImportInPlace,
    triggerHanddrawnImportInPlace,
  }
}
