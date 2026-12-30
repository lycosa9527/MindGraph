/**
 * Whether a saved diagram, MindMate chat, or seminar belongs in 我的作品库.
 */
import { seminarIsLive } from '@/composables/sidebar/librarySeminarPresentation'
import type { LibrarySeminarRow } from '@/composables/sidebar/librarySeminars'
import type { SavedDiagram } from '@/stores/savedDiagrams'

export function diagramInMyLibrary(diagram: SavedDiagram): boolean {
  if (diagram.share_role === 'recipient') {
    return true
  }
  if (typeof diagram.library_saved_at === 'string' && diagram.library_saved_at.trim()) {
    return true
  }
  return Boolean(diagram.folder_id)
}

export function conversationInMyLibrary(
  conversationId: string,
  libraryIds: ReadonlySet<string>
): boolean {
  return libraryIds.has(conversationId)
}

export function seminarInMyLibrary(seminar: LibrarySeminarRow): boolean {
  if (seminarIsLive(seminar)) {
    return true
  }
  return typeof seminar.library_saved_at === 'string' && seminar.library_saved_at.trim().length > 0
}
