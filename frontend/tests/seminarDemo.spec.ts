import { describe, expect, it } from 'vitest'

import {
  SEMINAR_DEMO_DIAGRAM,
  SEMINAR_DEMO_DIAGRAM_ID,
  seminarDemoDiagramMarker,
  seminarDemoDiagramSpec,
} from '@/components/mindmate/seminarDemo/seminarDemoDiagram'
import {
  SEMINAR_DEMO_HIGHLIGHTS,
  SEMINAR_DEMO_ITEMS,
  SEMINAR_DEMO_PEOPLE,
} from '@/components/mindmate/seminarDemo/seminarDemoScript'
import { parseMindmateDiagramLibraryId } from '@/utils/mindmateDiagramMeta'
import {
  forgetSharedCanvasDiagramPreview,
  peekSharedCanvasDiagramPreview,
  rememberSharedCanvasDiagramPreview,
} from '@/utils/mindmateSeminarDiagramLibrary'
import {
  type SeminarBackgroundFile,
  fetchSeminarBackgroundPreview,
  forgetSeminarLocalDocuments,
  rememberSeminarLocalDocument,
  seminarLiveFilename,
} from '@/utils/mindmateSeminarFolder'

describe('seminar demo script', () => {
  it('points every highlight at a transcript line and every speaker at the roster', () => {
    const ids = new Set(SEMINAR_DEMO_ITEMS.map((item) => item.id))
    const people = new Set(SEMINAR_DEMO_PEOPLE.map((person) => person.id))
    for (const item of SEMINAR_DEMO_HIGHLIGHTS) {
      expect(ids.has(item.sourceId)).toBe(true)
    }
    for (const item of SEMINAR_DEMO_ITEMS) {
      if (item.kind === 'speech') {
        expect(people.has(item.who)).toBe(true)
      }
    }
    expect(SEMINAR_DEMO_ITEMS.find((item) => item.id === 'm9')?.kind).toBe('agent')
  })
})

describe('seminar demo diagram', () => {
  it('pins the two children as the center topics', () => {
    const spec = seminarDemoDiagramSpec()
    expect(spec.left).toBe(SEMINAR_DEMO_DIAGRAM.leftTitle)
    expect(spec.right).toBe(SEMINAR_DEMO_DIAGRAM.rightTitle)
    expect(spec.left).toBe('小儿甲')
    expect(spec.right).toBe('小儿乙')
    expect(parseMindmateDiagramLibraryId(seminarDemoDiagramMarker())).toBe(SEMINAR_DEMO_DIAGRAM_ID)
  })

  it('keeps the spec in this tab until the sample closes', () => {
    const diagramId = '00000000-0000-4000-8000-0000000000ee'
    rememberSharedCanvasDiagramPreview({
      diagramId,
      title: '双气泡图',
      diagramType: 'double_bubble_map',
      spec: seminarDemoDiagramSpec(),
    })
    expect(peekSharedCanvasDiagramPreview(diagramId)?.diagramType).toBe('double_bubble_map')
    forgetSharedCanvasDiagramPreview(diagramId)
    expect(peekSharedCanvasDiagramPreview(diagramId)).toBeNull()
  })
})

function localShelfFile(): SeminarBackgroundFile {
  return {
    id: 'local-1',
    filename: 'note.txt',
    contentType: 'text/plain',
    sizeBytes: 2,
    uploaderName: '李老师',
    pinned: false,
    pinnedAt: null,
    createdAt: '2026-03-18T06:00:00+08:00',
    sourceMessageId: null,
    listed: true,
    artifact: false,
    kind: '',
    diagramId: null,
  }
}

describe('seminar local shelf', () => {
  it('previews prepared text without a seminar upload', async () => {
    const sessionId = 'seminar-demo-test'
    const file = localShelfFile()
    rememberSeminarLocalDocument(sessionId, file, '课文')
    expect(seminarLiveFilename(sessionId, file.id, 'fallback')).toBe('note.txt')
    await expect(fetchSeminarBackgroundPreview(sessionId, file.id)).resolves.toEqual({
      kind: 'text',
      text: '课文',
    })
    forgetSeminarLocalDocuments(sessionId)
    expect(seminarLiveFilename(sessionId, file.id, 'fallback')).toBe('fallback')
  })
})
