import { afterEach, describe, expect, it } from 'vitest'

import {
  ASK_DOWNLOAD_LOCATION_STORAGE_KEY,
  askDownloadLocation,
  readAskDownloadLocation,
  writeAskDownloadLocation,
} from '@/utils/askDownloadLocationPref'

describe('askDownloadLocationPref', () => {
  afterEach(() => {
    localStorage.removeItem(ASK_DOWNLOAD_LOCATION_STORAGE_KEY)
    writeAskDownloadLocation(false)
  })

  it('defaults to saving in the browser download folder', () => {
    expect(readAskDownloadLocation()).toBe(false)
  })

  it('remembers the toggle on this device', () => {
    writeAskDownloadLocation(true)
    expect(askDownloadLocation.value).toBe(true)
    expect(localStorage.getItem(ASK_DOWNLOAD_LOCATION_STORAGE_KEY)).toBe('1')
    writeAskDownloadLocation(false)
    expect(readAskDownloadLocation()).toBe(false)
    expect(localStorage.getItem(ASK_DOWNLOAD_LOCATION_STORAGE_KEY)).toBe('0')
  })
})
