import { zipSync } from 'fflate'
import { describe, expect, it } from 'vitest'

import { seminarFilePreviewMode, seminarPreviewFromResponse } from '@/utils/mindmateSeminarFolder'
import { officePlainTextFromBytes } from '@/utils/officePlainText'

describe('seminarFilePreviewMode', () => {
  it('treats Word uploads as office preview', () => {
    expect(
      seminarFilePreviewMode(
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        '从新服务器中部署MindGraph.docx'
      )
    ).toBe('office')
  })

  it('keeps a docx on the office path when the stored type is plain text', () => {
    expect(seminarFilePreviewMode('text/plain', '从服务器中部署MindGraph.docx')).toBe('office')
  })
})

function pack(entries: Record<string, string>): Uint8Array {
  const encoded: Record<string, Uint8Array> = {}
  for (const [name, xml] of Object.entries(entries)) {
    encoded[name] = new TextEncoder().encode(xml)
  }
  return zipSync(encoded)
}

describe('officePlainTextFromBytes', () => {
  it('reads Word paragraphs and keeps a text box on its own line', () => {
    const xml = [
      '<?xml version="1.0" encoding="UTF-8"?>',
      '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">',
      '<w:body><w:p><w:r><w:t>前</w:t></w:r>',
      '<w:r><w:txbxContent><w:p><w:r><w:t>框&#x2014;内</w:t></w:r></w:p></w:txbxContent></w:r>',
      '<w:r><w:t>后</w:t></w:r></w:p></w:body></w:document>',
    ].join('')
    const packed = pack({ 'word/document.xml': xml })
    expect(officePlainTextFromBytes('从服务器中部署MindGraph.docx', packed)).toBe('前后\n框—内')
  })

  it('reads slide text and shared spreadsheet strings', () => {
    const slide = '<p:sld><a:p><a:r><a:t>第一页</a:t></a:r></a:p></p:sld>'
    const sheet = '<sst><si><t>指标</t></si><si><t>课堂</t></si></sst>'
    expect(officePlainTextFromBytes('deck.pptx', pack({ 'ppt/slides/slide1.xml': slide }))).toBe(
      '第一页'
    )
    expect(officePlainTextFromBytes('sheet.xlsx', pack({ 'xl/sharedStrings.xml': sheet }))).toBe(
      '指标\n课堂'
    )
  })

  it('returns nothing for a legacy Word file or a broken zip', () => {
    expect(officePlainTextFromBytes('legacy.doc', new Uint8Array([0xd0, 0xcf, 0x11, 0xe0]))).toBe(
      ''
    )
    expect(officePlainTextFromBytes('broken.docx', new Uint8Array([0x50, 0x4b, 0x03, 0x04]))).toBe(
      ''
    )
  })
})

describe('seminarPreviewFromResponse', () => {
  it('reads extracted Office text when LibreOffice is unavailable', () => {
    const encoded = new TextEncoder().encode('研讨资源正文')
    expect(seminarPreviewFromResponse('text/plain; charset=utf-8', encoded)).toEqual({
      kind: 'text',
      text: '研讨资源正文',
    })
  })

  it('keeps converted PDF bytes for pdf.js', () => {
    const data = new Uint8Array([0x25, 0x50, 0x44, 0x46, 0x2d])
    expect(seminarPreviewFromResponse('application/pdf', data)).toEqual({
      kind: 'pdf',
      data,
    })
  })
})
