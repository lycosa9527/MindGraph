import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useKittySessionStore } from '@/stores/kittySession'
import {
  KITTY_TTS_ENABLED_STORAGE_KEY,
  hasStoredKittyTtsEnabled,
  kittyTtsEnabledPref,
  readKittyTtsEnabled,
  syncKittyTtsOnConnect,
  writeKittyTtsEnabled,
} from '@/utils/kittyTtsPref'

describe('kittyTtsPref', () => {
  afterEach(() => {
    localStorage.removeItem(KITTY_TTS_ENABLED_STORAGE_KEY)
    kittyTtsEnabledPref.value = true
  })

  it('defaults to speaking', () => {
    expect(readKittyTtsEnabled()).toBe(true)
    expect(hasStoredKittyTtsEnabled()).toBe(false)
  })

  it('remembers mute on this device', () => {
    writeKittyTtsEnabled(false)
    expect(kittyTtsEnabledPref.value).toBe(false)
    expect(hasStoredKittyTtsEnabled()).toBe(true)
    expect(localStorage.getItem(KITTY_TTS_ENABLED_STORAGE_KEY)).toBe('0')
    writeKittyTtsEnabled(true)
    expect(readKittyTtsEnabled()).toBe(true)
    expect(localStorage.getItem(KITTY_TTS_ENABLED_STORAGE_KEY)).toBe('1')
  })

  it('adopts the account default only before this browser has chosen', () => {
    const pushLocal = vi.fn()
    syncKittyTtsOnConnect(false, pushLocal)
    expect(readKittyTtsEnabled()).toBe(false)
    expect(pushLocal).not.toHaveBeenCalled()

    writeKittyTtsEnabled(true)
    syncKittyTtsOnConnect(false, pushLocal)
    expect(pushLocal).toHaveBeenCalledWith(true)
  })
})

describe('useKittySessionStore TTS preference', () => {
  beforeEach(() => {
    localStorage.removeItem(KITTY_TTS_ENABLED_STORAGE_KEY)
    kittyTtsEnabledPref.value = true
    setActivePinia(createPinia())
  })

  afterEach(() => {
    localStorage.removeItem(KITTY_TTS_ENABLED_STORAGE_KEY)
    kittyTtsEnabledPref.value = true
  })

  it('hydrates mute from storage and keeps it across session reset', () => {
    writeKittyTtsEnabled(false)
    setActivePinia(createPinia())
    const store = useKittySessionStore()
    expect(store.ttsEnabled).toBe(false)

    store.resetSessionUi()
    expect(store.ttsEnabled).toBe(false)
    expect(localStorage.getItem(KITTY_TTS_ENABLED_STORAGE_KEY)).toBe('0')
  })

  it('persists mute when the speaker toggle changes', () => {
    const store = useKittySessionStore()
    store.setTtsEnabled(false)
    expect(store.ttsEnabled).toBe(false)
    expect(readKittyTtsEnabled()).toBe(false)
    expect(localStorage.getItem(KITTY_TTS_ENABLED_STORAGE_KEY)).toBe('0')
  })
})
