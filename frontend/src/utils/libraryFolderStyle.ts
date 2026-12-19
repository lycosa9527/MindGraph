/**
 * Artwork colors for library folders.
 * Diagram folders use the mind-map papers; conversation folders use the
 * document-original note papers. Default is blue.
 */
import blueArt from '@/assets/library-folders/blue.png'
import conversationBlueArt from '@/assets/library-folders/conversation-blue.png'
import conversationGreenArt from '@/assets/library-folders/conversation-green.png'
import conversationOrangeArt from '@/assets/library-folders/conversation-orange.png'
import conversationPurpleArt from '@/assets/library-folders/conversation-purple.png'
import conversationTealArt from '@/assets/library-folders/conversation-teal.png'
import greenArt from '@/assets/library-folders/green.png'
import orangeArt from '@/assets/library-folders/orange.png'
import purpleArt from '@/assets/library-folders/purple.png'
import tealArt from '@/assets/library-folders/teal.png'

export const LIBRARY_FOLDER_STYLES = ['blue', 'orange', 'green', 'purple', 'teal'] as const

export type LibraryFolderStyle = (typeof LIBRARY_FOLDER_STYLES)[number]

export type LibraryFolderArtwork = 'diagram' | 'conversation'

export const DEFAULT_LIBRARY_FOLDER_STYLE: LibraryFolderStyle = 'blue'

const FOLDER_ART: Record<LibraryFolderStyle, string> = {
  blue: blueArt,
  orange: orangeArt,
  green: greenArt,
  purple: purpleArt,
  teal: tealArt,
}

const CONVERSATION_FOLDER_ART: Record<LibraryFolderStyle, string> = {
  blue: conversationBlueArt,
  orange: conversationOrangeArt,
  green: conversationGreenArt,
  purple: conversationPurpleArt,
  teal: conversationTealArt,
}

export const LIBRARY_FOLDER_STYLE_LABEL_KEYS: Record<LibraryFolderStyle, string> = {
  blue: 'sidebar.diagramHistory.folderStyleBlue',
  orange: 'sidebar.diagramHistory.folderStyleOrange',
  green: 'sidebar.diagramHistory.folderStyleGreen',
  purple: 'sidebar.diagramHistory.folderStylePurple',
  teal: 'sidebar.diagramHistory.folderStyleTeal',
}

export function normalizeFolderStyle(value: unknown): LibraryFolderStyle {
  return LIBRARY_FOLDER_STYLES.includes(value as LibraryFolderStyle)
    ? (value as LibraryFolderStyle)
    : DEFAULT_LIBRARY_FOLDER_STYLE
}

export function folderArtSrc(
  style: LibraryFolderStyle,
  artwork: LibraryFolderArtwork = 'diagram'
): string {
  return artwork === 'conversation' ? CONVERSATION_FOLDER_ART[style] : FOLDER_ART[style]
}
