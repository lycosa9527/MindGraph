/**
 * Context-aware conversational edit suggestions & guide items for Novak concept maps.
 *
 * Dynamically picks live concept & linking-phrase labels from the active canvas so
 * users immediately see natural one-click examples for adding/deleting nodes, links,
 * linking phrases, and expanding 3 interrelated concepts around any target node.
 */
import type { DiagramNode } from '@/types'

export type ConceptMapTranslate = {
  (key: string, fallback?: string): string
  (key: string, named: Record<string, unknown>): string
}

export interface ConceptMapGuideRow {
  id: string
  label: string
  labelKey: string
  pills: Array<{
    id: string
    label: string
    labelKey: string
    phrase: string
  }>
}

function pickCanvasLabels(
  nodes: readonly DiagramNode[] | undefined,
  t: ConceptMapTranslate
): {
  primaryConcept: string
  secondaryConcept: string
  linkingPhrase: string
} {
  const concepts: string[] = []
  const phrases: string[] = []
  for (const node of nodes ?? []) {
    const text = (node.text ?? '').trim()
    if (!text) continue
    if (node.type === 'linking_phrase' || node.data?.novakRole === 'linking_phrase') {
      phrases.push(text)
      continue
    }
    if (
      node.id === 'focus-question' ||
      node.id === 'topic' ||
      node.type === 'topic' ||
      node.type === 'center' ||
      node.type === 'boundary' ||
      node.data?.novakRole === 'focus_question'
    ) {
      continue
    }
    concepts.push(text)
  }

  const primaryConcept = concepts[1] ?? concepts[0] ?? t('conceptMap.novak.template.sunlight')
  const secondaryConcept = concepts[2] ?? concepts[0] ?? t('conceptMap.novak.template.seasonalTemp')
  const linkingPhrase = phrases[0] ?? t('conceptMap.novak.template.determinedBy')
  return { primaryConcept, secondaryConcept, linkingPhrase }
}

/** Welcome message shown in the one-sentence panel when editing a Novak concept map. */
export function conceptMapOneSentenceWelcome(t: ConceptMapTranslate): string {
  return t('conceptMap.novak.oneSentenceWelcome')
}

/** Rotating suggestion phrases tailored to the current concept map canvas. */
export function buildConceptMapOneSentenceSuggestions(
  nodes: readonly DiagramNode[] | undefined,
  t: ConceptMapTranslate
): string[] {
  const { primaryConcept, secondaryConcept, linkingPhrase } = pickCanvasLabels(nodes, t)
  return [
    t('conceptMap.novak.suggestExpand', { concept: primaryConcept }),
    t('conceptMap.novak.suggestAdd', { concept: primaryConcept }),
    t('conceptMap.novak.suggestConnect', {
      source: primaryConcept,
      target: secondaryConcept,
    }),
    t('conceptMap.novak.suggestDeleteConcept', { concept: secondaryConcept }),
    t('conceptMap.novak.suggestDeletePhrase', { phrase: linkingPhrase }),
    t('conceptMap.novak.suggestRenamePhrase', { phrase: linkingPhrase }),
  ]
}

/** Action-guide rows shown when the user clicks the Kitty icon inside 「对话式修改」. */
export function buildConceptMapOneSentenceGuideRows(
  nodes: readonly DiagramNode[] | undefined,
  t: ConceptMapTranslate
): ConceptMapGuideRow[] {
  const { primaryConcept, secondaryConcept, linkingPhrase } = pickCanvasLabels(nodes, t)
  return [
    {
      id: 'expand_around_node',
      label: t('conceptMap.novak.guideExpand'),
      labelKey: 'conceptMap.novak.guideExpand',
      pills: [
        {
          id: 'by_name',
          label: t('conceptMap.novak.pillByName'),
          labelKey: 'conceptMap.novak.pillByName',
          phrase: t('conceptMap.novak.suggestExpand', { concept: primaryConcept }),
        },
        {
          id: 'selected',
          label: t('conceptMap.novak.pillSelected'),
          labelKey: 'conceptMap.novak.pillSelected',
          phrase: t('conceptMap.novak.phraseExpandSelected'),
        },
      ],
    },
    {
      id: 'add_concept',
      label: t('conceptMap.novak.guideAddConcept'),
      labelKey: 'conceptMap.novak.guideAddConcept',
      pills: [
        {
          id: 'add_child',
          label: t('conceptMap.novak.pillAddLink'),
          labelKey: 'conceptMap.novak.pillAddLink',
          phrase: t('conceptMap.novak.phraseAddLinked', { concept: primaryConcept }),
        },
      ],
    },
    {
      id: 'delete_node',
      label: t('conceptMap.novak.guideDeleteConcept'),
      labelKey: 'conceptMap.novak.guideDeleteConcept',
      pills: [
        {
          id: 'by_name',
          label: t('conceptMap.novak.pillByName'),
          labelKey: 'conceptMap.novak.pillByName',
          phrase: t('conceptMap.novak.suggestDeleteConcept', { concept: secondaryConcept }),
        },
        {
          id: 'selected',
          label: t('conceptMap.novak.pillSelected'),
          labelKey: 'conceptMap.novak.pillSelected',
          phrase: t('conceptMap.novak.phraseDeleteSelected'),
        },
      ],
    },
    {
      id: 'add_link',
      label: t('conceptMap.novak.guideAddLink'),
      labelKey: 'conceptMap.novak.guideAddLink',
      pills: [
        {
          id: 'connect_two',
          label: t('conceptMap.novak.pillLinkTwo'),
          labelKey: 'conceptMap.novak.pillLinkTwo',
          phrase: t('conceptMap.novak.phraseConnectTwo', {
            source: primaryConcept,
            target: secondaryConcept,
            link: t('conceptMap.novak.template.influences'),
          }),
        },
      ],
    },
    {
      id: 'delete_link',
      label: t('conceptMap.novak.guideDeleteLink'),
      labelKey: 'conceptMap.novak.guideDeleteLink',
      pills: [
        {
          id: 'del_edge',
          label: t('conceptMap.novak.pillDeleteLink'),
          labelKey: 'conceptMap.novak.pillDeleteLink',
          phrase: t('conceptMap.novak.phraseDeleteLink', {
            source: primaryConcept,
            target: secondaryConcept,
          }),
        },
        {
          id: 'del_phrase',
          label: t('conceptMap.novak.pillDeletePhrase'),
          labelKey: 'conceptMap.novak.pillDeletePhrase',
          phrase: t('conceptMap.novak.suggestDeletePhrase', { phrase: linkingPhrase }),
        },
      ],
    },
    {
      id: 'update_phrase',
      label: t('conceptMap.novak.guideRename'),
      labelKey: 'conceptMap.novak.guideRename',
      pills: [
        {
          id: 'rename_phrase',
          label: t('conceptMap.novak.pillEditPhrase'),
          labelKey: 'conceptMap.novak.pillEditPhrase',
          phrase: t('conceptMap.novak.phraseRenamePhrase', {
            phrase: linkingPhrase,
            next: t('conceptMap.novak.template.dependsOn'),
          }),
        },
      ],
    },
  ]
}
