import { describe, expect, it } from 'vitest'

import { knowledgeButtonOn, nextKnowledgeFolderId } from '@/utils/diagramKnowledgeSelection'
import { documentWorkTone, folderIsReady, folderWorkTone } from '@/utils/knowledgeWorkTone'

describe('diagram knowledge selection', () => {
  it('leaves a new diagram with no folder', () => {
    expect(knowledgeButtonOn(null, true)).toBe(false)
    expect(nextKnowledgeFolderId(null, 1, false)).toBeNull()
  })

  it('replaces the previous folder and clears it on a second click', () => {
    expect(nextKnowledgeFolderId(null, 1, true)).toBe(1)
    expect(nextKnowledgeFolderId(1, 2, true)).toBe(2)
    expect(nextKnowledgeFolderId(2, 2, true)).toBeNull()
    expect(knowledgeButtonOn(2, true)).toBe(true)
  })

  it('does not activate a folder until every file has a usable version', () => {
    expect(nextKnowledgeFolderId(1, 9, false)).toBe(1)
    expect(knowledgeButtonOn(9, false)).toBe(false)
  })

  it.each([
    { processing_count: 1, failed_count: 0, tone: 'working' },
    { processing_count: 0, failed_count: 1, tone: 'failed' },
  ])('keeps a $tone replacement selectable without hiding its status', ({ tone, ...counts }) => {
    const folder = { document_count: 2, completed_count: 1, personal_rag_ready: true, ...counts }
    expect(folderWorkTone(folder)).toBe(tone)
    expect(nextKnowledgeFolderId(null, 9, folderIsReady(folder))).toBe(9)
    expect(knowledgeButtonOn(9, folderIsReady(folder))).toBe(true)
    expect(folderIsReady({ ...folder, personal_rag_ready: false })).toBe(false)
  })

  it('respects an explicit refusal even when every upload is complete', () => {
    const folder = { document_count: 1, completed_count: 1, personal_rag_ready: false }
    expect(folderWorkTone(folder)).toBe('ready')
    expect(folderIsReady(folder)).toBe(false)
  })
})

describe('knowledge work tone', () => {
  it('colors a file by its stored status', () => {
    expect(documentWorkTone('pending')).toBe('working')
    expect(documentWorkTone('processing')).toBe('working')
    expect(documentWorkTone('failed')).toBe('failed')
    expect(documentWorkTone('completed')).toBe('ready')
  })

  it('uses work counts for folder readiness on older servers', () => {
    expect(folderWorkTone({ document_count: 0, completed_count: 0 })).toBe('idle')
    expect(
      folderWorkTone({
        document_count: 2,
        completed_count: 1,
        processing_count: 1,
        failed_count: 0,
      })
    ).toBe('working')
    expect(
      folderWorkTone({
        document_count: 2,
        completed_count: 1,
        processing_count: 0,
        failed_count: 1,
      })
    ).toBe('failed')
    const ready = { document_count: 2, completed_count: 2, processing_count: 0, failed_count: 0 }
    expect(folderWorkTone(ready)).toBe('ready')
    expect(folderIsReady(ready)).toBe(true)
    expect(folderIsReady({ document_count: 2, completed_count: 1, processing_count: 1 })).toBe(
      false
    )
  })
})
