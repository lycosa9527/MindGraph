/**
 * Locale-aware placeholder strings for new diagrams and concept map edge/topic logic.
 */
import { isLocaleLoaded } from '@/i18n'
import { registerLocaleLabelCacheInvalidator } from '@/i18n/localeLabelCache'
import type { LocaleCode } from '@/i18n/locales'
import { UI_LOCALE_CODES } from '@/i18n/locales'
import { translateForUiLocale } from '@/i18n/translateForUiLocale'
import type { DiagramType } from '@/types'
import { isWhitespaceOnlyNodeText } from '@/utils/nodeEditableText'

function localesForLabelCache(): LocaleCode[] {
  return UI_LOCALE_CODES.filter((loc) => isLocaleLoaded(loc))
}

function defaultsT(key: string, locale: LocaleCode, params?: Record<string, unknown>): string {
  return translateForUiLocale(key, locale, params)
}

/**
 * True when label text is still the blank diagram template for circle map (any UI locale).
 * Used so Insert equation replaces the template instead of appending after "Topic" / "Context n".
 */
export function isCircleMapDefaultNodeLabel(nodeId: string, text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return true
  for (const loc of UI_LOCALE_CODES) {
    if (nodeId === 'topic') {
      if (trimmed === defaultsT('diagram.defaults.topic', loc)) return true
      continue
    }
    const m = /^context-(\d+)$/.exec(nodeId)
    if (m) {
      const idx = parseInt(m[1], 10)
      if (Number.isFinite(idx) && idx >= 0) {
        if (trimmed === defaultsT('diagram.defaults.contextN', loc, { n: idx + 1 })) return true
      }
    }
    for (let n = 1; n <= 30; n++) {
      if (trimmed === defaultsT('diagram.defaults.contextN', loc, { n })) return true
    }
  }
  return false
}

export function isBubbleMapDefaultNodeLabel(nodeId: string, text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return true
  for (const loc of UI_LOCALE_CODES) {
    if (nodeId === 'topic') {
      if (trimmed === defaultsT('diagram.defaults.topic', loc)) return true
      continue
    }
    const m = /^bubble-(\d+)$/.exec(nodeId)
    if (m) {
      const idx = parseInt(m[1], 10)
      if (Number.isFinite(idx) && idx >= 0) {
        if (trimmed === defaultsT('diagram.defaults.attributeN', loc, { n: idx + 1 })) return true
      }
    }
    for (let n = 1; n <= 30; n++) {
      if (trimmed === defaultsT('diagram.defaults.attributeN', loc, { n })) return true
    }
  }
  return false
}

export function isDoubleBubbleDefaultNodeLabel(nodeId: string, text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return true
  for (const loc of UI_LOCALE_CODES) {
    if (nodeId === 'left-topic') {
      if (trimmed === defaultsT('diagram.defaults.topicA', loc)) return true
    } else if (nodeId === 'right-topic') {
      if (trimmed === defaultsT('diagram.defaults.topicB', loc)) return true
    } else {
      const sim = /^similarity-(\d+)$/.exec(nodeId)
      if (sim) {
        const idx = parseInt(sim[1], 10)
        if (Number.isFinite(idx) && idx >= 0) {
          if (trimmed === defaultsT('diagram.doubleBubble.similarityN', loc, { n: idx + 1 })) {
            return true
          }
        }
      }
      const ld = /^left-diff-(\d+)$/.exec(nodeId)
      if (ld) {
        const idx = parseInt(ld[1], 10)
        if (Number.isFinite(idx) && idx >= 0) {
          if (trimmed === defaultsT('diagram.doubleBubble.differenceAn', loc, { n: idx + 1 })) {
            return true
          }
        }
      }
      const rd = /^right-diff-(\d+)$/.exec(nodeId)
      if (rd) {
        const idx = parseInt(rd[1], 10)
        if (Number.isFinite(idx) && idx >= 0) {
          if (trimmed === defaultsT('diagram.doubleBubble.differenceBn', loc, { n: idx + 1 })) {
            return true
          }
        }
      }
      for (let n = 1; n <= 30; n++) {
        if (trimmed === defaultsT('diagram.doubleBubble.similarityN', loc, { n })) return true
        if (trimmed === defaultsT('diagram.doubleBubble.differenceAn', loc, { n })) return true
        if (trimmed === defaultsT('diagram.doubleBubble.differenceBn', loc, { n })) return true
      }
    }
  }
  return false
}

export function isMultiFlowDefaultNodeLabel(nodeId: string, text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return true
  for (const loc of UI_LOCALE_CODES) {
    if (nodeId === 'event') {
      if (trimmed === defaultsT('diagram.defaults.mainEvent', loc)) return true
      continue
    }
    let m = /^cause-(\d+)$/.exec(nodeId)
    if (m) {
      const idx = parseInt(m[1], 10)
      if (Number.isFinite(idx) && idx >= 0) {
        if (trimmed === defaultsT('diagram.defaults.causeN', loc, { n: idx + 1 })) return true
      }
      continue
    }
    m = /^effect-(\d+)$/.exec(nodeId)
    if (m) {
      const idx = parseInt(m[1], 10)
      if (Number.isFinite(idx) && idx >= 0) {
        if (trimmed === defaultsT('diagram.defaults.effectN', loc, { n: idx + 1 })) return true
      }
    }
    for (let n = 1; n <= 30; n++) {
      if (trimmed === defaultsT('diagram.defaults.causeN', loc, { n })) return true
      if (trimmed === defaultsT('diagram.defaults.effectN', loc, { n })) return true
    }
  }
  return false
}

function isFlowMapDefaultStepOrSubstepText(trimmed: string, loc: LocaleCode): boolean {
  for (let n = 1; n <= 30; n++) {
    if (trimmed === defaultsT('diagram.defaults.stepN', loc, { n })) return true
  }
  for (let n = 1; n <= 20; n++) {
    for (let m = 1; m <= 20; m++) {
      if (trimmed === defaultsT('diagram.defaults.substepNM', loc, { n, m })) return true
    }
  }
  return false
}

export function isFlowMapDefaultNodeLabel(nodeId: string, text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return true
  for (const loc of UI_LOCALE_CODES) {
    if (nodeId === 'flow-topic') {
      if (trimmed === defaultsT('diagram.defaults.process', loc)) return true
      continue
    }
    let m = /^flow-step-(\d+)$/.exec(nodeId)
    if (m) {
      const idx = parseInt(m[1], 10)
      if (Number.isFinite(idx) && idx >= 0) {
        if (trimmed === defaultsT('diagram.defaults.stepN', loc, { n: idx + 1 })) return true
      }
      continue
    }
    m = /^flow-substep-(\d+)-(\d+)$/.exec(nodeId)
    if (m) {
      const stepIdx = parseInt(m[1], 10)
      const subIdx = parseInt(m[2], 10)
      if (Number.isFinite(stepIdx) && Number.isFinite(subIdx) && stepIdx >= 0 && subIdx >= 0) {
        if (
          trimmed ===
          defaultsT('diagram.defaults.substepNM', loc, { n: stepIdx + 1, m: subIdx + 1 })
        ) {
          return true
        }
      }
      continue
    }
    if (isFlowMapDefaultStepOrSubstepText(trimmed, loc)) return true
  }
  return false
}

export function isTreeMapDefaultNodeLabel(nodeId: string, text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return true
  for (const loc of UI_LOCALE_CODES) {
    if (nodeId === 'tree-topic') {
      if (trimmed === defaultsT('diagram.defaults.rootTopic', loc)) return true
      continue
    }
    if (nodeId === 'dimension-label') {
      if (trimmed === defaultsT('diagram.labelNode.clickToSet', loc)) return true
      continue
    }
    let m = /^tree-cat-(\d+)$/.exec(nodeId)
    if (m) {
      const idx = parseInt(m[1], 10)
      if (Number.isFinite(idx) && idx >= 0) {
        if (trimmed === defaultsT('diagram.defaults.categoryN', loc, { n: idx + 1 })) return true
      }
      continue
    }
    m = /^tree-leaf-(\d+)-(\d+)$/.exec(nodeId)
    if (m) {
      const catIdx = parseInt(m[1], 10)
      const leafIdx = parseInt(m[2], 10)
      if (Number.isFinite(catIdx) && Number.isFinite(leafIdx) && catIdx >= 0 && leafIdx >= 0) {
        if (
          trimmed === defaultsT('diagram.defaults.itemNM', loc, { n: catIdx + 1, m: leafIdx + 1 })
        ) {
          return true
        }
      }
    }
    for (let n = 1; n <= 30; n++) {
      if (trimmed === defaultsT('diagram.defaults.categoryN', loc, { n })) return true
    }
    for (let n = 1; n <= 20; n++) {
      for (let m = 1; m <= 20; m++) {
        if (trimmed === defaultsT('diagram.defaults.itemNM', loc, { n, m })) return true
      }
    }
  }
  return false
}

export function isBraceMapDefaultNodeLabel(nodeId: string, text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return true
  for (const loc of UI_LOCALE_CODES) {
    if (nodeId === 'brace-whole') {
      if (trimmed === defaultsT('diagram.defaults.topic', loc)) return true
      continue
    }
    if (nodeId === 'dimension-label') {
      if (trimmed === defaultsT('diagram.labelNode.clickToSet', loc)) return true
      continue
    }
    let m = /^brace-part-(\d+)$/.exec(nodeId)
    if (m) {
      const idx = parseInt(m[1], 10)
      if (Number.isFinite(idx) && idx >= 0) {
        if (trimmed === defaultsT('diagram.defaults.partN', loc, { n: idx + 1 })) return true
      }
      continue
    }
    m = /^brace-subpart-(\d+)-(\d+)$/.exec(nodeId)
    if (m) {
      const pi = parseInt(m[1], 10)
      const si = parseInt(m[2], 10)
      if (Number.isFinite(pi) && Number.isFinite(si) && pi >= 0 && si >= 0) {
        if (trimmed === defaultsT('diagram.defaults.subpartNM', loc, { n: pi + 1, m: si + 1 })) {
          return true
        }
      }
    }
    for (let n = 1; n <= 30; n++) {
      if (trimmed === defaultsT('diagram.defaults.partN', loc, { n })) return true
    }
    for (let n = 1; n <= 20; n++) {
      for (let m = 1; m <= 20; m++) {
        if (trimmed === defaultsT('diagram.defaults.subpartNM', loc, { n, m })) return true
      }
    }
  }
  return false
}

export function isBridgeMapDefaultNodeLabel(nodeId: string, text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return true
  for (const loc of UI_LOCALE_CODES) {
    if (nodeId === 'dimension-label') {
      if (trimmed === defaultsT('diagram.labelNode.clickToSet', loc)) return true
      continue
    }
    let m = /^pair-(\d+)-left$/.exec(nodeId)
    if (m) {
      const idx = parseInt(m[1], 10)
      if (Number.isFinite(idx) && idx >= 0) {
        if (trimmed === defaultsT('diagram.defaults.bridgeItemAN', loc, { n: idx + 1 })) return true
      }
      continue
    }
    m = /^pair-(\d+)-right$/.exec(nodeId)
    if (m) {
      const idx = parseInt(m[1], 10)
      if (Number.isFinite(idx) && idx >= 0) {
        if (trimmed === defaultsT('diagram.defaults.bridgeItemBN', loc, { n: idx + 1 })) return true
      }
    }
    for (let n = 1; n <= 30; n++) {
      if (trimmed === defaultsT('diagram.defaults.bridgeItemAN', loc, { n })) return true
      if (trimmed === defaultsT('diagram.defaults.bridgeItemBN', loc, { n })) return true
    }
  }
  return false
}

function isMindmapDefaultBranchOrChildText(trimmed: string, loc: LocaleCode): boolean {
  for (let n = 1; n <= 30; n++) {
    if (trimmed === defaultsT('diagram.defaults.branchN', loc, { n })) return true
  }
  for (let n = 1; n <= 20; n++) {
    for (let child = 1; child <= 20; child++) {
      if (trimmed === defaultsT('diagram.defaults.childNM', loc, { n, m: child })) return true
    }
  }
  return false
}

export function isMindmapDefaultNodeLabel(nodeId: string, text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return true
  for (const loc of UI_LOCALE_CODES) {
    if (nodeId === 'topic') {
      if (trimmed === defaultsT('diagram.defaults.centralTopic', loc)) return true
      continue
    }
    // Legacy IDs from old default templates: branch_N and sub_N_M
    let m = /^branch_(\d+)$/.exec(nodeId)
    if (m) {
      const idx = parseInt(m[1], 10)
      if (Number.isFinite(idx) && idx >= 0) {
        if (trimmed === defaultsT('diagram.defaults.branchN', loc, { n: idx + 1 })) return true
      }
      continue
    }
    m = /^sub_(\d+)_(\d+)$/.exec(nodeId)
    if (m) {
      const bi = parseInt(m[1], 10)
      const ci = parseInt(m[2], 10)
      if (Number.isFinite(bi) && Number.isFinite(ci) && bi >= 0 && ci >= 0) {
        if (trimmed === defaultsT('diagram.defaults.childNM', loc, { n: bi + 1, m: ci + 1 })) {
          return true
        }
      }
      continue
    }
    // After identity invert, node.id is a UUID. Leftover positional ids
    // (`branch-r-1-0`) still appear until load-migrate. Default-ness is the
    // label text against branchN / childNM combinations.
    if (isMindmapDefaultBranchOrChildText(trimmed, loc)) return true
  }
  return false
}

/**
 * Labels written onto a node when the user inserts one and has not edited it.
 * Equality against the catalog, not a "starts with 新 / New" prefix.
 */
const INSERTED_BLANK_LABEL_KEYS = [
  'braceMap.defaultSubpartFirst',
  'braceMap.defaultSubpartSecond',
  'canvas.toolbar.newAssociation',
  'canvas.toolbar.newAttribute',
  'canvas.toolbar.newBranch',
  'canvas.toolbar.newCause',
  'canvas.toolbar.newChild',
  'canvas.toolbar.newEffect',
  'canvas.toolbar.newItemA',
  'canvas.toolbar.newItemB',
  'canvas.toolbar.newPart',
  'canvas.toolbar.newStep',
  'canvas.toolbar.newSubpart',
  'canvas.toolbar.newSubstep',
  'diagram.newAttribute',
  'diagram.newBranch',
  'diagram.newBridgeLeft',
  'diagram.newBridgeRight',
  'diagram.newCategory',
  'diagram.newCause',
  'diagram.newChild',
  'diagram.newConcept',
  'diagram.newContext',
  'diagram.newEffect',
  'diagram.newItem',
  'diagram.newLeftDifference',
  'diagram.newPart',
  'diagram.newRightDifference',
  'diagram.newSimilarity',
  'diagram.newStep',
  'diagram.newSubitem',
  'diagram.newSubpart',
  'diagram.newSubstep',
] as const

/** Older canvases stored this before the catalog keys existed. */
const LEGACY_INSERTED_BLANK_LABELS = ['新节点', 'New Node']

let cachedInsertedBlankLabels: ReadonlySet<string> | null = null

export function isInsertedBlankNodeLabel(text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return false
  if (cachedInsertedBlankLabels === null) {
    const labels = new Set<string>(LEGACY_INSERTED_BLANK_LABELS.map((label) => label.toLowerCase()))
    for (const loc of UI_LOCALE_CODES) {
      for (const key of INSERTED_BLANK_LABEL_KEYS) {
        const value = defaultsT(key, loc).trim()
        if (value) labels.add(value.toLowerCase())
      }
    }
    cachedInsertedBlankLabels = labels
  }
  return cachedInsertedBlankLabels.has(trimmed.toLowerCase())
}

/** "Enter text" / "输入文本" labels for newly inserted nodes (all UI locales). */
let cachedEditablePlaceholderLabels: readonly string[] | null = null

export function getAllEditablePlaceholderLabels(): readonly string[] {
  if (cachedEditablePlaceholderLabels === null) {
    const labels = new Set<string>()
    for (const loc of UI_LOCALE_CODES) {
      const full = defaultsT('diagram.editable.placeholder', loc)
      labels.add(full)
      labels.add(full.replace(/[….]{1,3}$/u, ''))
    }
    cachedEditablePlaceholderLabels = [...labels]
  }
  return cachedEditablePlaceholderLabels
}

export function isEditablePlaceholderLabel(text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return false
  return getAllEditablePlaceholderLabels().includes(trimmed)
}

/**
 * True when node label should render muted (low-contrast placeholder chrome).
 *
 * Only whitespace and the editable "Enter text" / "输入文本" labels are muted.
 * Seeded template defaults (主题, 联想1, 属性1, …) keep full theme contrast
 * (#ffffff on topic blues, #333333 on pastel branches) — baseline 7c7df0d3.
 * Math-insert still uses {@link shouldReplaceLabelWithMathInsert} separately.
 */
export function isNodeDisplayPlaceholderLabel(
  _diagramType: DiagramType | null | undefined,
  _nodeId: string,
  text: string
): boolean {
  if (isWhitespaceOnlyNodeText(text)) return true
  const trimmed = text.trim()
  if (!trimmed) return false
  return isEditablePlaceholderLabel(trimmed)
}

function conceptT(key: string, lang: LocaleCode): string {
  return translateForUiLocale(key, lang)
}

export function getConceptMapFocusQuestionPrefix(lang: LocaleCode): string {
  return conceptT('diagram.conceptMap.focusQuestionPrefix', lang)
}

/** Bare focus-question heading with no colon or body (e.g. "焦点问题" / "Focus question"). */
export function getConceptMapFocusQuestionEmptyLabel(lang: LocaleCode): string {
  return getConceptMapFocusQuestionPrefix(lang)
    .replace(/[：:]\s*$/, '')
    .trim()
}

export function getConceptMapFocusQuestionSuffix(lang: LocaleCode): string {
  return conceptT('diagram.conceptMap.focusQuestionSuffix', lang)
}

export function getConceptMapFocusQuestionDefault(lang: LocaleCode): string {
  return getConceptMapFocusQuestionPrefix(lang) + getConceptMapFocusQuestionSuffix(lang)
}

export function getConceptMapRootConceptText(lang: LocaleCode): string {
  return conceptT('diagram.conceptMap.rootConcept', lang)
}

/** Edge label for topic → default root concept (mirrors 的根概念). */
export function getConceptMapTopicRootRelationshipLabel(lang: LocaleCode): string {
  return conceptT('diagram.conceptMap.topicRootRelationship', lang)
}

/** Known labels for the topic → root edge (saved diagrams may use any UI locale). */
let cachedTopicRootRelationshipLabels: readonly string[] | null = null

export function getAllTopicRootRelationshipLabels(): readonly string[] {
  if (cachedTopicRootRelationshipLabels === null) {
    cachedTopicRootRelationshipLabels = localesForLabelCache().map((l) =>
      getConceptMapTopicRootRelationshipLabel(l)
    )
  }
  return cachedTopicRootRelationshipLabels
}

/** Known default root concept node texts. */
let cachedRootConceptNodeTexts: readonly string[] | null = null

export function getAllRootConceptNodeTexts(): readonly string[] {
  if (cachedRootConceptNodeTexts === null) {
    cachedRootConceptNodeTexts = localesForLabelCache().map((l) => getConceptMapRootConceptText(l))
  }
  return cachedRootConceptNodeTexts
}

/** Default focus question topic strings (for muted styling). */
let cachedFocusQuestionDefaults: readonly string[] | null = null

export function getAllFocusQuestionDefaults(): readonly string[] {
  if (cachedFocusQuestionDefaults === null) {
    cachedFocusQuestionDefaults = localesForLabelCache().map((l) =>
      getConceptMapFocusQuestionDefault(l)
    )
  }
  return cachedFocusQuestionDefaults
}

function invalidateDiagramDefaultLabelCaches(): void {
  cachedTopicRootRelationshipLabels = null
  cachedRootConceptNodeTexts = null
  cachedFocusQuestionDefaults = null
  cachedEditablePlaceholderLabels = null
  cachedInsertedBlankLabels = null
}

registerLocaleLabelCacheInvalidator(invalidateDiagramDefaultLabelCaches)

export function stripConceptMapFocusQuestionPrefix(raw: string): string {
  const trimmed = raw.trim()
  const lowerTrimmed = trimmed.toLowerCase()
  for (const loc of UI_LOCALE_CODES) {
    const prefix = getConceptMapFocusQuestionPrefix(loc)
    if (prefix && trimmed.startsWith(prefix)) {
      return trimmed.slice(prefix.length).trim()
    }
    const bare = prefix.replace(/[：:]\s*$/, '').trim()
    if (bare && lowerTrimmed === bare.toLowerCase()) {
      return ''
    }
  }
  const FALLBACK_PREFIXES = ['焦点问题：', '焦点问题:', '焦點問題：', '焦點問題:']
  for (const prefix of FALLBACK_PREFIXES) {
    if (trimmed.startsWith(prefix)) {
      return trimmed.slice(prefix.length).trim()
    }
  }
  if (trimmed === '焦点问题' || trimmed === '焦點問題') {
    return ''
  }
  const enPrefixMatch = /^focus\s+question(?:\s*[:：]\s*|$)/i.exec(trimmed)
  if (enPrefixMatch) {
    return trimmed.slice(enPrefixMatch[0].length).trim()
  }
  return trimmed
}

const FOCUS_QUESTION_CJK_RE = /[\u4e00-\u9fff\u3400-\u4dbf]/
const FOCUS_QUESTION_LATIN_RE = /[A-Za-z]/

/**
 * Resolves the effective display/save locale for a concept-map focus question banner:
 * - CJK body -> Chinese prefix (preserving Simplified vs Traditional UI choice)
 * - English-only Latin body -> 'en' ('Focus question: ')
 * - Empty body -> respects explicit English prefix or diagram content language hint, else uiLang
 */
export function resolveConceptMapFocusQuestionLocale(
  fullLabel: string,
  uiLang: LocaleCode,
  contentLangHint?: string | null
): LocaleCode {
  const trimmed = fullLabel.trim()
  const body = stripConceptMapFocusQuestionPrefix(trimmed).trim()
  if (body) {
    if (FOCUS_QUESTION_CJK_RE.test(body)) {
      return uiLang === 'zh-tw' ? 'zh-tw' : 'zh'
    }
    if (FOCUS_QUESTION_LATIN_RE.test(body)) {
      return 'en'
    }
  }
  if (/^focus\s+question(?:\s*[:：]|$)/i.test(trimmed)) {
    return 'en'
  }
  const normalizedHint = (contentLangHint ?? '').trim().toLowerCase()
  if (normalizedHint === 'en' || normalizedHint.startsWith('en-')) {
    return 'en'
  }
  return uiLang
}

/**
 * Splits a stored focus-question label into a fixed i18n prefix, editable body (any prior locale
 * prefix is stripped), and the placeholder suffix for the resolved focus-question language.
 */
export function getConceptMapFocusQuestionEditableSplit(
  fullLabel: string,
  uiLang: LocaleCode,
  contentLangHint?: string | null
): { prefix: string; body: string; defaultSuffix: string } {
  const effectiveLang = resolveConceptMapFocusQuestionLocale(fullLabel, uiLang, contentLangHint)
  return {
    prefix: getConceptMapFocusQuestionPrefix(effectiveLang),
    body: stripConceptMapFocusQuestionPrefix(fullLabel),
    defaultSuffix: getConceptMapFocusQuestionSuffix(effectiveLang),
  }
}

const LEGACY_ZH_SC_FOCUS_QUESTION_DEFAULT = '焦点问题:请输入'

export function isDefaultFocusQuestionLabel(label: string): boolean {
  const t = label.trim()
  if (getAllFocusQuestionDefaults().includes(t)) return true
  return t === LEGACY_ZH_SC_FOCUS_QUESTION_DEFAULT
}

export function focusQuestionMutedParts(label: string): { prefix: string; suffix: string } | null {
  const t = label.trim()
  for (const loc of UI_LOCALE_CODES) {
    const def = getConceptMapFocusQuestionDefault(loc)
    if (t === def) {
      return {
        prefix: getConceptMapFocusQuestionPrefix(loc),
        suffix: getConceptMapFocusQuestionSuffix(loc),
      }
    }
  }
  return null
}

/**
 * When Insert equation runs on a node that still shows the blank-template label (any locale),
 * replace the whole label with the math snippet instead of appending after "Topic" / step name, etc.
 */
export function shouldReplaceLabelWithMathInsert(
  diagramType: DiagramType | null | undefined,
  nodeId: string,
  text: string
): boolean {
  if (!diagramType) return false
  const trimmed = text.trim()
  if (!trimmed) return true
  const normalized: DiagramType = diagramType === 'mind_map' ? 'mindmap' : diagramType
  switch (normalized) {
    case 'circle_map':
      return isCircleMapDefaultNodeLabel(nodeId, text)
    case 'bubble_map':
      return isBubbleMapDefaultNodeLabel(nodeId, text)
    case 'double_bubble_map':
      return isDoubleBubbleDefaultNodeLabel(nodeId, text)
    case 'multi_flow_map':
      return isMultiFlowDefaultNodeLabel(nodeId, text)
    case 'flow_map':
      return isFlowMapDefaultNodeLabel(nodeId, text)
    case 'tree_map':
      return isTreeMapDefaultNodeLabel(nodeId, text)
    case 'brace_map':
      return isBraceMapDefaultNodeLabel(nodeId, text)
    case 'bridge_map':
      return isBridgeMapDefaultNodeLabel(nodeId, text)
    case 'mindmap':
      return isMindmapDefaultNodeLabel(nodeId, text)
    case 'concept_map':
      if (nodeId === 'topic') return isDefaultFocusQuestionLabel(text)
      if (nodeId.startsWith('concept-')) {
        return getAllRootConceptNodeTexts().includes(trimmed)
      }
      return false
    default:
      return false
  }
}
