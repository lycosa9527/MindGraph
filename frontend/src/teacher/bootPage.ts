/**
 * Optional boot payload baked into a teacher handout HTML file.
 * WorkBuddy canvas-only pages inject this tag; the gallery handout omits it.
 */
export const TEACHER_BOOT_SCRIPT_ID = 'mindgraph-teacher-boot'
export const TEACHER_BOOT_DIAGRAM_ID = 'teacher-boot'

export interface TeacherBootPage {
  canvasOnly: boolean
  storageId: string
  diagramId: string
  title: string
  diagramType: string
  spec: Record<string, unknown>
  language: string
}

let cached: TeacherBootPage | null | undefined

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return null
  }
  return value as Record<string, unknown>
}

function readBootText(): string {
  if (typeof document === 'undefined') {
    return ''
  }
  return document.getElementById(TEACHER_BOOT_SCRIPT_ID)?.textContent?.trim() ?? ''
}

/** Parse the injected boot JSON. Invalid payloads are ignored. */
export function parseTeacherBootPage(raw: string): TeacherBootPage | null {
  if (!raw) {
    return null
  }
  let parsed: unknown
  try {
    parsed = JSON.parse(raw) as unknown
  } catch {
    return null
  }
  const row = asRecord(parsed)
  if (!row) {
    return null
  }
  const spec = asRecord(row.spec)
  const title = typeof row.title === 'string' ? row.title.trim() : ''
  const diagramType =
    typeof row.diagram_type === 'string'
      ? row.diagram_type.trim()
      : typeof row.diagramType === 'string'
        ? row.diagramType.trim()
        : ''
  if (!spec || !title || !diagramType) {
    return null
  }
  const storageId =
    typeof row.storageId === 'string' && row.storageId.trim()
      ? row.storageId.trim()
      : typeof row.storage_id === 'string' && row.storage_id.trim()
        ? row.storage_id.trim()
        : 'page'
  const diagramId =
    typeof row.diagramId === 'string' && row.diagramId.trim()
      ? row.diagramId.trim()
      : typeof row.diagram_id === 'string' && row.diagram_id.trim()
        ? row.diagram_id.trim()
        : TEACHER_BOOT_DIAGRAM_ID
  return {
    canvasOnly: row.canvasOnly === true || row.canvas_only === true,
    storageId,
    diagramId,
    title,
    diagramType,
    spec,
    language: typeof row.language === 'string' && row.language.trim() ? row.language.trim() : 'zh',
  }
}

export function readTeacherBootPage(): TeacherBootPage | null {
  if (cached !== undefined) {
    return cached
  }
  cached = parseTeacherBootPage(readBootText())
  return cached
}

export function isTeacherCanvasOnly(): boolean {
  return Boolean(readTeacherBootPage()?.canvasOnly)
}

export function teacherBootUiLocale(): 'zh' | 'en' {
  return readTeacherBootPage()?.language === 'en' ? 'en' : 'zh'
}

export function resetTeacherBootPageCache(): void {
  cached = undefined
}
