import { describe, expect, it } from 'vitest'

import {
  isCreateClassFormReady,
  parseStudentNameLines,
} from '@/composables/learningSpace/classAdminForm'

describe('parseStudentNameLines', () => {
  it('splits on newlines, commas, Chinese commas, and semicolons', () => {
    expect(parseStudentNameLines('张三\n李四,王五，赵六;钱七；孙八')).toEqual([
      '张三',
      '李四',
      '王五',
      '赵六',
      '钱七',
      '孙八',
    ])
  })

  it('trims tokens and drops empty segments', () => {
    expect(parseStudentNameLines('  a  , ,  b  \n  \n  c  ')).toEqual(['a', 'b', 'c'])
  })

  it('returns an empty array for blank input', () => {
    expect(parseStudentNameLines('')).toEqual([])
    expect(parseStudentNameLines('   ,  ;  ')).toEqual([])
  })
})

describe('isCreateClassFormReady', () => {
  const valid = {
    name: '高一(1)班',
    teacherUserId: 42,
    maxStudents: 60,
  }

  it('accepts valid fields', () => {
    expect(isCreateClassFormReady(valid)).toBe(true)
    expect(isCreateClassFormReady({ ...valid, maxStudents: 1 })).toBe(true)
    expect(isCreateClassFormReady({ ...valid, maxStudents: 200 })).toBe(true)
    expect(isCreateClassFormReady({ ...valid, name: '  trimmed  ' })).toBe(true)
  })

  it('rejects empty or whitespace-only class name', () => {
    expect(isCreateClassFormReady({ ...valid, name: '' })).toBe(false)
    expect(isCreateClassFormReady({ ...valid, name: '   ' })).toBe(false)
  })

  it('rejects non-positive teacher user id', () => {
    expect(isCreateClassFormReady({ ...valid, teacherUserId: 0 })).toBe(false)
    expect(isCreateClassFormReady({ ...valid, teacherUserId: -1 })).toBe(false)
    expect(isCreateClassFormReady({ ...valid, teacherUserId: Number.NaN })).toBe(false)
  })

  it('rejects maxStudents outside 1–200', () => {
    expect(isCreateClassFormReady({ ...valid, maxStudents: 0 })).toBe(false)
    expect(isCreateClassFormReady({ ...valid, maxStudents: 201 })).toBe(false)
    expect(isCreateClassFormReady({ ...valid, maxStudents: Number.NaN })).toBe(false)
  })
})