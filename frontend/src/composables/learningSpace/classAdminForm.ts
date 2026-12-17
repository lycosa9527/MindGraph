/** Shared parse/validate helpers for Learning Space class admin forms. */

export function parseStudentNameLines(text: string): string[] {
  return text
    .split(/[\n,，;；]+/)
    .map((s) => s.trim())
    .filter(Boolean)
}

export type CreateClassFormFields = {
  name: string
  teacherUserId: number
  maxStudents: number
}

export function isCreateClassFormReady({
  name,
  teacherUserId,
  maxStudents,
}: CreateClassFormFields): boolean {
  if (!name.trim()) return false
  if (!Number.isFinite(teacherUserId) || teacherUserId <= 0) return false
  if (!Number.isFinite(maxStudents) || maxStudents < 1 || maxStudents > 200) return false
  return true
}