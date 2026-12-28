import { describe, expect, it } from 'vitest'

import {
  LibraryImportError,
  convertLibraryImportSpecToMg,
  libraryImportAccept,
  libraryImportTitle,
  mindMapSpecFromDocumentText,
  parseLibraryImportFile,
} from '@/utils/libraryFileImport'
import { encodeMgFileContents } from '@/utils/mgInterchange'

describe('mindMapSpecFromDocumentText', () => {
  it('turns markdown headings into a mind map', () => {
    const spec = mindMapSpecFromDocumentText(
      ['# 课堂结构', '## 导入', '### 提问', '## 练习'].join('\n'),
      'lesson'
    )
    expect(spec).toEqual({
      type: 'mind_map',
      topic: '课堂结构',
      children: [{ text: '导入', children: [{ text: '提问' }] }, { text: '练习' }],
    })
  })

  it('uses the first plain line as the topic', () => {
    const spec = mindMapSpecFromDocumentText('光合作用\n光反应\n暗反应', 'notes')
    expect(spec.topic).toBe('光合作用')
    expect(spec.children).toEqual([{ text: '光反应' }, { text: '暗反应' }])
  })

  it('rejects empty text', () => {
    expect(() => mindMapSpecFromDocumentText('  \n', 'empty')).toThrow(LibraryImportError)
  })
})

describe('parseLibraryImportFile', () => {
  it('advertises the accept list for each card', () => {
    expect(libraryImportAccept('mg')).toBe('.mg')
    expect(libraryImportAccept('mindmap')).toBe('.md,.markdown,.xmind,.mmap,.xmmap,.cmap')
    expect(libraryImportAccept('sketch')).toContain('.png')
  })

  it('imports a markdown file as a mind map', async () => {
    const file = new File(['# 备课提纲\n## 目标\n'], 'lesson.md', { type: 'text/markdown' })
    const spec = await parseLibraryImportFile(file, 'mindmap')
    expect(libraryImportTitle(spec, file.name)).toBe('备课提纲')
    expect(spec.children).toEqual([{ text: '目标' }])
  })

  it('converts an imported mind map into a laid-out .mg spec', async () => {
    const file = new File(['# 备课提纲\n## 目标\n'], 'lesson.md', { type: 'text/markdown' })
    const spec = await parseLibraryImportFile(file, 'mindmap')
    const mgSpec = await convertLibraryImportSpecToMg(spec)
    expect(mgSpec.type).toBe('mind_map')
    expect(Array.isArray(mgSpec.nodes)).toBe(true)
    expect((mgSpec.nodes as unknown[]).length).toBeGreaterThan(1)
    expect(Array.isArray(mgSpec.connections)).toBe(true)
  })

  it('imports a Novak concept-map persist .mg file', async () => {
    const spec = {
      type: 'concept_map',
      focus_question: '为什么地球上会有四季变化？',
      nodes: [
        { id: 'topic', text: '为什么地球上会有四季变化？', type: 'topic' },
        { id: 'c1', text: '地球公转', type: 'branch' },
      ],
      connections: [{ id: 'e1', source: 'topic', target: 'c1' }],
    }
    const bytes = await encodeMgFileContents(JSON.stringify(spec), '1.1')
    const file = new File([bytes], 'seasons.mg', { type: 'application/octet-stream' })
    const parsed = await parseLibraryImportFile(file, 'mg')
    expect(parsed.type).toBe('concept_map')
    expect(Array.isArray(parsed.nodes)).toBe(true)
    expect(libraryImportTitle(parsed, file.name)).toBe('为什么地球上会有四季变化？')
  })

  it('rejects a file that does not match the chosen card', async () => {
    const file = new File(['hello'], 'notes.txt', { type: 'text/plain' })
    await expect(parseLibraryImportFile(file, 'mindmap')).rejects.toMatchObject({
      messageKey: 'sidebar.libraryImport.invalidFile',
    })
  })
})
