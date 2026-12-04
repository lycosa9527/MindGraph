/**
 * Gallery diagram cards as animation elements. The id is stored on the slide
 * like a node entrance, and the card on the page carries the matching target.
 */
import { quickAccessDiagramCards } from '@/config/landingQuickAccess'
import type { TrainingAnimNode } from '@/config/trainingElementAnims'

export const GALLERY_CARD_PREFIX = 'card:'

export function galleryCardNodeId(type: string): string {
  return `${GALLERY_CARD_PREFIX}${type}`
}

export function galleryCardType(nodeId: string): string | null {
  if (!nodeId.startsWith(GALLERY_CARD_PREFIX)) return null
  const type = nodeId.slice(GALLERY_CARD_PREFIX.length)
  return type || null
}

/** One row per card on the MindGraph gallery, in the order the page shows them. */
export function galleryCardAnimNodes(): TrainingAnimNode[] {
  return quickAccessDiagramCards.map((card) => ({
    id: galleryCardNodeId(card.type),
    text: '',
    labelKey: card.titleKey,
    glyph: 'card',
  }))
}
