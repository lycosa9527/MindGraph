import { describe, expect, it } from 'vitest'

import {
  DEFAULT_LIBRARY_FOLDER_STYLE,
  LIBRARY_FOLDER_STYLES,
  folderArtSrc,
  normalizeFolderStyle,
} from '@/utils/libraryFolderStyle'

describe('normalizeFolderStyle', () => {
  it('keeps the five design colors', () => {
    expect(LIBRARY_FOLDER_STYLES).toEqual(['blue', 'orange', 'green', 'purple', 'teal'])
    for (const style of LIBRARY_FOLDER_STYLES) {
      expect(normalizeFolderStyle(style)).toBe(style)
    }
  })

  it('falls back to blue', () => {
    expect(DEFAULT_LIBRARY_FOLDER_STYLE).toBe('blue')
    expect(normalizeFolderStyle(undefined)).toBe('blue')
    expect(normalizeFolderStyle('pink')).toBe('blue')
  })

  it('uses note-paper art for conversation folders', () => {
    for (const style of LIBRARY_FOLDER_STYLES) {
      expect(folderArtSrc(style, 'conversation')).not.toBe(folderArtSrc(style, 'diagram'))
    }
  })
})
