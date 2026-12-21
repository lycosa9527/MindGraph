/**
 * Device preference: Kitty spoken replies in 对话式修改 and mobile Kitty.
 * On by default. Survives diagram switches and reloads.
 */
import { shallowRef } from 'vue'

export const KITTY_TTS_ENABLED_STORAGE_KEY = 'mindgraph.kitty.ttsEnabled'

function readStoredKittyTtsEnabled(): boolean {
  if (typeof localStorage === 'undefined') {
    return true
  }
  try {
    return localStorage.getItem(KITTY_TTS_ENABLED_STORAGE_KEY) !== '0'
  } catch {
    return true
  }
}

/** True when Kitty should speak replies on this browser. */
export const kittyTtsEnabledPref = shallowRef(readStoredKittyTtsEnabled())

export function readKittyTtsEnabled(): boolean {
  return kittyTtsEnabledPref.value
}

/** True after this browser has saved an explicit speaker choice. */
export function hasStoredKittyTtsEnabled(): boolean {
  if (typeof localStorage === 'undefined') {
    return false
  }
  try {
    const raw = localStorage.getItem(KITTY_TTS_ENABLED_STORAGE_KEY)
    return raw === '0' || raw === '1'
  } catch {
    return false
  }
}

export function writeKittyTtsEnabled(enabled: boolean): void {
  kittyTtsEnabledPref.value = enabled
  if (typeof localStorage === 'undefined') {
    return
  }
  try {
    localStorage.setItem(KITTY_TTS_ENABLED_STORAGE_KEY, enabled ? '1' : '0')
  } catch {
    /* Private mode can block storage; the in-memory choice still applies this visit. */
  }
}

/**
 * Align this socket with the saved speaker choice.
 * A stored browser choice wins; otherwise adopt the account default from connect.
 */
export function syncKittyTtsOnConnect(
  serverEnabled: unknown,
  pushLocal: (enabled: boolean) => void
): void {
  if (!hasStoredKittyTtsEnabled() && typeof serverEnabled === 'boolean') {
    writeKittyTtsEnabled(serverEnabled)
    return
  }
  pushLocal(readKittyTtsEnabled())
}
