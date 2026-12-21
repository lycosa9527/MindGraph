/**
 * After a canvas export, tell the user where the file went.
 * Desktop downloads point at the browser downloads list.
 * Phones usually share the file; a download fallback points at Files.
 */
import { h } from 'vue'

import { ArrowUp, Share2 } from '@lucide/vue'

import {
  getDefaultElNotificationOptions,
  loadElNotification,
} from '@/composables/core/notifications'
import { bilingualNotifyMessage } from '@/i18n/bilingualNotifyMessage'
import type { DeliverExportResult } from '@/utils/deliverExportFile'
import { computeIsMobileClient } from '@/utils/isMobileClient'

const HINT_MS = 7000

function showExportHint(key: string, icon: typeof ArrowUp, iconClass: string): void {
  const defaults = getDefaultElNotificationOptions()
  void loadElNotification().then((ElNotification) => {
    ElNotification({
      message: bilingualNotifyMessage(key),
      type: 'info',
      duration: HINT_MS,
      ...defaults,
      customClass: `${defaults.customClass} export-hint-notification`,
      icon: h(icon, {
        size: 20,
        class: iconClass,
        'aria-hidden': 'true',
      }),
    })
  })
}

export function notifyCanvasExportDelivered(result: DeliverExportResult): void {
  if (result === 'shared') {
    showExportHint('canvas.export.checkShareSheet', Share2, 'export-hint-toast__share')
    return
  }
  if (result !== 'downloaded') {
    return
  }
  const key = computeIsMobileClient()
    ? 'canvas.export.checkMobileDownloads'
    : 'canvas.export.checkBrowserDownloads'
  showExportHint(key, ArrowUp, 'export-hint-toast__arrow')
}
