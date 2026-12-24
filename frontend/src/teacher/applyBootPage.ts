/**
 * Seed the boot diagram into IndexedDB before the teacher router starts.
 */
import { readTeacherBootPage } from './bootPage'
import { getDiagramRecord, putDiagramRecord } from './diagramDb'

export async function applyTeacherBootPage(): Promise<void> {
  const boot = readTeacherBootPage()
  if (!boot) {
    return
  }
  const existing = await getDiagramRecord(boot.diagramId)
  if (existing) {
    return
  }
  const stamp = new Date().toISOString()
  await putDiagramRecord({
    id: boot.diagramId,
    title: boot.title,
    diagram_type: boot.diagramType,
    spec: boot.spec,
    language: boot.language,
    thumbnail: null,
    is_pinned: false,
    folder_id: null,
    source_channel: 'teacher-boot',
    created_at: stamp,
    updated_at: stamp,
  })
}
