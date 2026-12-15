/**
 * One toast while a seminar transcript is opening.
 * A slow open says to wait. The count advances only when another page is still coming.
 */
import { type VNode, h } from 'vue'

import { Info } from '@lucide/vue'

import {
  getDefaultElNotificationOptions,
  loadElNotification,
} from '@/composables/core/notifications'
import { bilingualNotifyMessage } from '@/i18n/bilingualNotifyMessage'

const SEMINAR_TRANSCRIPT_LOAD_STEP = 50
const SHOW_AFTER_MS = 400

type LoadHandle = { close: () => void }

let token = 0
let active = false
let shown = false
let dismissed = false
let paintSerial = 0
let handle: LoadHandle | null = null
let timer: ReturnType<typeof setTimeout> | null = null
let pending: { loaded: number; total: number } | null = null

export function seminarTranscriptLoadToken(): number | null {
  return active ? token : null
}

export function beginSeminarTranscriptLoad(): number {
  token += 1
  const issued = token
  active = true
  shown = false
  dismissed = false
  pending = null
  closeHandle()
  clearTimer()
  timer = setTimeout(() => {
    if (issued === token && active) {
      paint(issued)
    }
  }, SHOW_AFTER_MS)
  return issued
}

export function noteSeminarTranscriptProgress(loaded: number, total: number): void {
  if (!active || dismissed || total <= SEMINAR_TRANSCRIPT_LOAD_STEP || loaded <= 0) {
    return
  }
  pending = { loaded, total }
  if (shown) {
    paint(token)
  }
}

export function finishSeminarTranscriptLoad(issued?: number): void {
  if (issued != null && issued !== token) {
    return
  }
  if (!active && issued == null) {
    return
  }
  active = false
  pending = null
  clearTimer()
  token += 1
  closeHandle()
}

function clearTimer(): void {
  if (timer != null) {
    clearTimeout(timer)
    timer = null
  }
}

function closeHandle(): void {
  paintSerial += 1
  handle?.close()
  handle = null
}

function paint(issued: number): void {
  if (!active || issued !== token || dismissed) {
    return
  }
  const message = toastMessage()
  const paintId = ++paintSerial
  shown = true
  void loadElNotification().then((ElNotification) => {
    if (paintId !== paintSerial || issued !== token || !active || dismissed) {
      return
    }
    handle?.close()
    handle = ElNotification({
      message,
      type: 'info',
      duration: 0,
      ...getDefaultElNotificationOptions(),
      icon: h(Info, { size: 20 }),
      onClose: () => {
        if (paintId !== paintSerial) {
          return
        }
        handle = null
        dismissed = true
      },
    })
  })
}

function toastMessage(): string | VNode {
  if (pending) {
    return bilingualNotifyMessage('mindmate.seminar.transcriptLoadProgress', pending)
  }
  return bilingualNotifyMessage('mindmate.seminar.transcriptLoading')
}
