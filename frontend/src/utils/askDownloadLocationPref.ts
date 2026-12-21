/**
 * Device preference: ask where to save each canvas export.
 * Off by default, so files go to the browser download folder.
 */
import { shallowRef } from 'vue'

export const ASK_DOWNLOAD_LOCATION_STORAGE_KEY = 'mindgraph.askDownloadLocation'

function readStoredAskDownloadLocation(): boolean {
  if (typeof localStorage === 'undefined') {
    return false
  }
  try {
    return localStorage.getItem(ASK_DOWNLOAD_LOCATION_STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

/** True when this browser should ask for a save location on each canvas export. */
export const askDownloadLocation = shallowRef(readStoredAskDownloadLocation())

export function readAskDownloadLocation(): boolean {
  return askDownloadLocation.value
}

export function writeAskDownloadLocation(enabled: boolean): void {
  askDownloadLocation.value = enabled
  if (typeof localStorage === 'undefined') {
    return
  }
  try {
    localStorage.setItem(ASK_DOWNLOAD_LOCATION_STORAGE_KEY, enabled ? '1' : '0')
  } catch {
    /* Private mode can block storage; the in-memory choice still applies this visit. */
  }
}
