import { describe, expect, it } from 'vitest'

import {
  authPageBypassPath,
  getSafePostAuthPath,
  resolvePostAuthPath,
  signedInHomePath,
  siteRootPath,
} from '@/utils/authRedirect'

describe('app entry', () => {
  it('opens the MindGraph gallery from the desktop site root', () => {
    expect(siteRootPath('teacher', false)).toBe('/mindgraph')
    expect(siteRootPath(undefined, false)).toBe('/mindgraph')
    expect(siteRootPath('student', false)).toBe('/learning-space')
  })

  it('keeps the phone site root on the module hub', () => {
    expect(siteRootPath('teacher', true)).toBe('/m')
    expect(siteRootPath('student', true)).toBe('/m')
  })

  it('sends sign-in with no target to the gallery, including on a phone', () => {
    expect(signedInHomePath('teacher', false)).toBe('/mindgraph')
    expect(signedInHomePath('teacher', true)).toBe('/m/mindgraph')
    expect(resolvePostAuthPath('teacher', undefined, false)).toBe('/mindgraph')
    expect(resolvePostAuthPath('teacher', '', true)).toBe('/m/mindgraph')
    expect(resolvePostAuthPath('teacher', '/canvas?diagramId=1', false)).toBe('/canvas?diagramId=1')
  })

  it('sends students who had no real target to learning space', () => {
    expect(resolvePostAuthPath('student', undefined, false)).toBe('/learning-space')
    expect(resolvePostAuthPath('student', '/', true)).toBe('/m/learning-space')
    expect(resolvePostAuthPath('student', '/mindmate', false)).toBe('/learning-space')
    expect(resolvePostAuthPath('student', '/m/mindmate', true)).toBe('/m/learning-space')
    expect(resolvePostAuthPath('student', '/mindgraph', false)).toBe('/mindgraph')
  })

  it('skips the login page to the same place as the site root, except students', () => {
    expect(authPageBypassPath('teacher', false)).toBe('/mindgraph')
    expect(authPageBypassPath('teacher', true)).toBe('/m')
    expect(authPageBypassPath('student', false)).toBe('/learning-space')
    expect(authPageBypassPath('student', true)).toBe('/m/learning-space')
  })

  it('rejects an open redirect and falls back to the gallery', () => {
    expect(getSafePostAuthPath('//evil.example')).toBe('/mindgraph')
    expect(getSafePostAuthPath('https://evil.example')).toBe('/mindgraph')
  })
})
