import { describe, expect, it } from 'vitest'

import { useMindClassroomCaptionLayout } from '@/composables/mindMap/useMindClassroomCaptionLayout'

describe('useMindClassroomCaptionLayout', () => {
  it('starts in the short 1–2 line caption view', () => {
    const caption = useMindClassroomCaptionLayout()
    expect(caption.isShort.value).toBe(true)
    expect(caption.isHidden.value).toBe(false)
  })

  it('toggles Short between the compact and full caption', () => {
    const caption = useMindClassroomCaptionLayout()
    caption.toggleShort()
    expect(caption.isShort.value).toBe(false)
    expect(caption.isHidden.value).toBe(false)
    caption.toggleShort()
    expect(caption.isShort.value).toBe(true)
  })

  it('hides the caption card and restores the last visible layout', () => {
    const caption = useMindClassroomCaptionLayout()
    caption.toggleShort()
    caption.toggleMinimize()
    expect(caption.isHidden.value).toBe(true)
    caption.toggleMinimize()
    expect(caption.isHidden.value).toBe(false)
    expect(caption.isShort.value).toBe(false)
  })

  it('lets Short bring a hidden caption back as the compact view', () => {
    const caption = useMindClassroomCaptionLayout()
    caption.toggleMinimize()
    caption.toggleShort()
    expect(caption.isShort.value).toBe(true)
    expect(caption.isHidden.value).toBe(false)
  })
})
