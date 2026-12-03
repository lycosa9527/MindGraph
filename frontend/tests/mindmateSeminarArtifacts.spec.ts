import { describe, expect, it } from 'vitest'

import {
  collectSeminarDiagramArtifacts,
  mergeSeminarDiagramArtifacts,
  mergeSeminarDocumentArtifacts,
  seminarDiagramCanvasId,
  seminarDiagramSaveTarget,
  seminarShelfKeepsArtifact,
  seminarTranscriptVisuals,
} from '@/utils/mindmateSeminarArtifacts'

describe('collectSeminarDiagramArtifacts', () => {
  it('keeps a canvas share that only embeds the diagram id', () => {
    const diagramId = '11111111-1111-4111-8111-111111111111'
    const found = collectSeminarDiagramArtifacts([
      {
        id: 9,
        content: `勾股定理的思维导图\n![勾股定理的思维导图](/api/diagrams/${diagramId}/preview)\n<!-- mg-diagram-id:${diagramId} -->`,
      },
    ])
    expect(found).toEqual([
      {
        previewId: diagramId,
        label: '勾股定理的思维导图',
        messageId: 9,
        imagePath: `/api/diagrams/${diagramId}/preview`,
        diagramId,
      },
    ])
  })

  it('keeps a library id that is only in the image alt', () => {
    const diagramId = '11111111-1111-4111-8111-111111111111'
    const found = collectSeminarDiagramArtifacts([
      {
        id: 7,
        content: `![mg:${diagramId}](https://cdn.example/pic.png)`,
      },
    ])
    expect(found).toEqual([
      {
        previewId: diagramId,
        label: '',
        messageId: 7,
        imagePath: 'https://cdn.example/pic.png',
        diagramId,
      },
    ])
  })

  it('keeps one row when a later line repeats the same library id', () => {
    const diagramId = '11111111-1111-4111-8111-111111111111'
    const found = collectSeminarDiagramArtifacts([
      {
        id: 3,
        content: `![勾股定理的思维导图](/api/temp_images/dingtalk_abcd1234_1.png?sig=abc)\n<!-- mg-diagram-id:${diagramId} -->`,
      },
      {
        id: 9,
        content: `![again](/api/diagrams/${diagramId}/preview)\n<!-- mg-diagram-id:${diagramId} -->`,
      },
    ])
    expect(found).toHaveLength(1)
    expect(found[0]?.previewId).toBe('abcd1234')
    expect(found[0]?.imagePath).toBe('/api/temp_images/dingtalk_abcd1234_1.png?sig=abc')
  })
})

describe('seminarDiagramCanvasId', () => {
  const diagramId = '11111111-1111-4111-8111-111111111111'

  it('opens a library preview through the shared canvas', () => {
    expect(
      seminarDiagramCanvasId({
        previewId: diagramId,
        label: '勾股定理的思维导图',
        messageId: 9,
        imagePath: `/api/diagrams/${diagramId}/preview`,
        diagramId,
      })
    ).toBe(diagramId)
  })

  it('opens a signed temp PNG through the shared canvas when the library id is known', () => {
    expect(
      seminarDiagramCanvasId({
        previewId: 'abcd1234',
        label: '勾股定理的思维导图',
        messageId: 3,
        imagePath: '/api/temp_images/dingtalk_abcd1234_1.png?sig=abc',
        diagramId,
      })
    ).toBe(diagramId)
  })

  it('saves a shelved mind map through the shared canvas, and a temp PNG through its preview id', () => {
    const shelved = seminarDiagramSaveTarget({
      previewId: diagramId,
      label: '勾股定理的思维导图',
      messageId: null,
      imagePath: '',
      diagramId,
    })
    const preview = seminarDiagramSaveTarget({
      previewId: 'abcd1234',
      label: '草图',
      messageId: 3,
      imagePath: '/api/temp_images/dingtalk_abcd1234_1.png?sig=abc',
      diagramId: null,
    })
    expect(shelved).toEqual({ kind: 'canvas', id: diagramId })
    expect(preview).toEqual({ kind: 'preview', id: 'abcd1234' })
  })

  it('keeps a temp PNG as an image when the chat never saved a library id', () => {
    expect(
      seminarDiagramCanvasId({
        previewId: 'abcd1234',
        label: '草图',
        messageId: 3,
        imagePath: '/api/temp_images/dingtalk_abcd1234_1.png?sig=abc',
        diagramId: null,
      })
    ).toBe('')
  })
})

describe('seminarTranscriptVisuals', () => {
  it('drops a blank row and lowercases the library id', () => {
    const visuals = seminarTranscriptVisuals({
      diagrams: [
        { preview_id: '  ' },
        {
          preview_id: 'ABCD1234',
          label: '勾股定理的思维导图',
          message_id: 4,
          image_path: '/api/temp_images/dingtalk_ABCD1234_1.png',
          diagram_id: '11111111-1111-4111-8111-111111111111'.toUpperCase(),
        },
      ],
      documents: [
        { id: '', url: '' },
        { title: '课时设计', url: 'https://files.example/lesson.docx' },
      ],
    })
    expect(visuals.diagrams.map((item) => item.previewId)).toEqual(['abcd1234'])
    expect(visuals.diagrams[0]?.diagramId).toBe('11111111-1111-4111-8111-111111111111')
    expect(visuals.diagrams[0]?.imagePath).toBe('/api/temp_images/dingtalk_ABCD1234_1.png')
    expect(visuals.documents.map((item) => item.title)).toEqual(['课时设计'])
  })
})

describe('seminarShelfKeepsArtifact', () => {
  it('keeps a mind map in 产物 after it is also filed under 资源', () => {
    expect(seminarShelfKeepsArtifact('resource', { artifact: true })).toBe(true)
    expect(seminarShelfKeepsArtifact('artifact', { artifact: true })).toBe(true)
  })

  it('drops 产物 when the diagram leaves that shelf', () => {
    expect(seminarShelfKeepsArtifact('resource', { artifact: false })).toBe(false)
    expect(seminarShelfKeepsArtifact('removed', { artifact: true })).toBe(false)
    expect(seminarShelfKeepsArtifact('removed', { artifact: true }, 'artifact')).toBe(false)
  })

  it('keeps 产物 when the diagram is only removed from 资源', () => {
    expect(seminarShelfKeepsArtifact('removed', { artifact: true }, 'resource')).toBe(true)
  })
})

describe('mergeSeminarDiagramArtifacts', () => {
  it('keeps a transcript diagram that the loaded page no longer contains', () => {
    const diagramId = '11111111-1111-4111-8111-111111111111'
    const merged = mergeSeminarDiagramArtifacts(
      [],
      [
        {
          previewId: diagramId,
          label: '勾股定理的思维导图',
          messageId: 4,
          imagePath: `/api/temp_images/dingtalk_abcd1234_1.png`,
          diagramId,
        },
      ]
    )
    expect(merged).toHaveLength(1)
    expect(merged[0]?.label).toBe('勾股定理的思维导图')
  })

  it('lists a shelved diagram once and fills its preview from the transcript', () => {
    const diagramId = '11111111-1111-4111-8111-111111111111'
    const merged = mergeSeminarDiagramArtifacts(
      [
        {
          previewId: diagramId,
          label: '勾股定理的思维导图',
          messageId: 4,
          imagePath: '',
          diagramId,
        },
      ],
      [
        {
          previewId: 'abcd1234',
          label: '勾股定理的思维导图',
          messageId: 4,
          imagePath: '/api/temp_images/dingtalk_abcd1234_1.png',
          diagramId,
        },
      ]
    )
    expect(merged).toHaveLength(1)
    expect(merged[0]?.imagePath).toBe('/api/temp_images/dingtalk_abcd1234_1.png')
  })
})

describe('mergeSeminarDocumentArtifacts', () => {
  it('keeps a transcript document that is not already an archived file', () => {
    const merged = mergeSeminarDocumentArtifacts(
      [],
      [
        {
          id: 'https://files.example/lesson.docx',
          title: '课时设计',
          url: 'https://files.example/lesson.docx',
          messageId: 2,
        },
      ]
    )
    expect(merged.map((item) => item.title)).toEqual(['课时设计'])
  })
})
