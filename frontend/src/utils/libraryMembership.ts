/**
 * Whether a saved diagram or MindMate chat belongs in 我的成果库.
 */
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
