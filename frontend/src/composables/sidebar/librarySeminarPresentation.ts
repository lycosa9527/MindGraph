/**
 * Library seminar cards: live or ended, school or cross-school, roster text.
 */
import type { LibrarySeminarRow } from '@/composables/sidebar/librarySeminars'

export type SeminarLibraryKind = 'all' | 'live' | 'ended'

export const SEMINAR_LIBRARY_KINDS: readonly SeminarLibraryKind[] = ['all', 'live', 'ended']

export function seminarIsLive(row: LibrarySeminarRow): boolean {
  if (row.live === true) {
    return true
  }
  return !row.ended_at
}

export function seminarIsCrossSchool(row: LibrarySeminarRow): boolean {
  return row.cross_school === true || row.visibility === 'network'
}

export function seminarIconClass(row: LibrarySeminarRow | undefined): string {
  if (!row || !seminarIsLive(row)) {
    return 'is-seminar-ended'
  }
  return seminarIsCrossSchool(row) ? 'is-seminar-cross' : 'is-seminar-org'
}

export function seminarModeLabelKey(
  row: LibrarySeminarRow | undefined
):
  | 'sidebar.mindmateSeminarHistory.visibilityNetwork'
  | 'sidebar.mindmateSeminarHistory.visibilityOrg' {
  if (row && seminarIsCrossSchool(row)) {
    return 'sidebar.mindmateSeminarHistory.visibilityNetwork'
  }
  return 'sidebar.mindmateSeminarHistory.visibilityOrg'
}

export function matchesSeminarKind(row: LibrarySeminarRow, kind: SeminarLibraryKind): boolean {
  if (kind === 'all') {
    return true
  }
  if (kind === 'live') {
    return seminarIsLive(row)
  }
  return !seminarIsLive(row)
}

export function seminarMemberNames(row: LibrarySeminarRow | undefined, locale: string): string {
  const names = (row?.members ?? [])
    .map((member) => String(member.name || '').trim())
    .filter((name) => name.length > 0)
  if (names.length === 0) {
    return ''
  }
  const separator = locale === 'zh' || locale === 'zh-tw' ? '、' : ', '
  return names.join(separator)
}
