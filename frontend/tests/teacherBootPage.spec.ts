import { afterEach, describe, expect, it } from 'vitest'

import {
  TEACHER_BOOT_SCRIPT_ID,
  parseTeacherBootPage,
  readTeacherBootPage,
  resetTeacherBootPageCache,
  teacherBootUiLocale,
} from '@/teacher/bootPage'

describe('teacher boot page', () => {
  afterEach(() => {
    document.getElementById(TEACHER_BOOT_SCRIPT_ID)?.remove()
    resetTeacherBootPageCache()
  })

  it('reads a canvas-only diagram payload from the boot tag', () => {
    const boot = parseTeacherBootPage(
      JSON.stringify({
        canvasOnly: true,
        storageId: 'abc',
        title: '光合作用',
        diagram_type: 'mind_map',
        spec: { topic: '光合作用', children: [] },
        language: 'zh',
      })
    )
    expect(boot?.canvasOnly).toBe(true)
    expect(boot?.diagramType).toBe('mind_map')
    expect(boot?.title).toBe('光合作用')
    expect(boot?.storageId).toBe('abc')
  })

  it('ignores a broken boot tag', () => {
    expect(parseTeacherBootPage('{')).toBeNull()
    expect(parseTeacherBootPage('{"title":"x"}')).toBeNull()
  })

  it('reads the tag from the document', () => {
    const tag = document.createElement('script')
    tag.id = TEACHER_BOOT_SCRIPT_ID
    tag.type = 'application/json'
    tag.textContent = JSON.stringify({
      canvas_only: true,
      title: '猫和狗',
      diagram_type: 'double_bubble_map',
      spec: { left: '猫', right: '狗' },
    })
    document.head.appendChild(tag)
    expect(readTeacherBootPage()?.canvasOnly).toBe(true)
    expect(readTeacherBootPage()?.diagramType).toBe('double_bubble_map')
  })

  it('uses English chrome when the boot language is en', () => {
    const tag = document.createElement('script')
    tag.id = TEACHER_BOOT_SCRIPT_ID
    tag.type = 'application/json'
    tag.textContent = JSON.stringify({
      canvasOnly: true,
      title: 'Photosynthesis',
      diagram_type: 'mind_map',
      spec: { topic: 'Photosynthesis', children: [] },
      language: 'en',
    })
    document.head.appendChild(tag)
    expect(teacherBootUiLocale()).toBe('en')
  })
})
