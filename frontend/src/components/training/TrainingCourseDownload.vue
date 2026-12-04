<script setup lang="ts">
/**
 * Live course download, shown as the usual corner toast.
 */
import { computed, defineComponent, h, onUnmounted, watch } from 'vue'

import { Check, CircleX, Info } from '@lucide/vue'

import {
  getDefaultElNotificationOptions,
  loadElNotification,
} from '@/composables/core/notifications'
import { startCourseLan, stopCourseLan } from '@/composables/training/courseLanShare'
import {
  beginCoursePack,
  coursePack,
  failCoursePack,
  formatPackSpeed,
  resetCoursePack,
  retryFailedCoursePack,
  runCoursePack,
} from '@/composables/training/coursePackCache'
import { bilingualNotifyMessage, joinNotifyMessages } from '@/i18n/bilingualNotifyMessage'
import { resolveBilingual } from '@/i18n/resolveBilingual'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import { apiRequestJson } from '@/utils/apiClient'
import { shouldSkipTrainingFollow } from '@/utils/trainingClient'

const training = useTrainingStore()
const auth = useAuthStore()
let hideTimer = 0
let toast: { close: () => void } | null = null
let shownPhase = ''
let listFailed = false

const DownloadBody = defineComponent({
  name: 'CoursePackDownloadToast',
  setup() {
    return () => {
      const title = resolveBilingual('training.pack.downloading')
      const lan = coursePack.viaLan ? resolveBilingual('training.pack.lan') : null
      const speed = formatPackSpeed(coursePack.speedBps)
      const count = `${coursePack.done}/${coursePack.total}`
      const meta = lan ? `${speed} · ${lan.primary} · ${count}` : `${speed} · ${count}`
      const presenterMeta = lan?.secondary ? `${speed} · ${lan.secondary} · ${count}` : meta
      const secondary = title.secondary ? `${title.secondary} · ${presenterMeta}` : meta
      return h('span', { class: 'i18n-toast' }, [
        h('span', { class: 'i18n-toast__primary' }, title.primary),
        h('span', { class: 'i18n-toast__secondary' }, secondary),
      ])
    }
  },
})

const token = computed(() => {
  const snap = training.snapshot
  const live = snap.state === 'live' || snap.state === 'paused'
  if (!live || !snap.course_id || !snap.session_id || snap.org_id == null) return ''
  if (shouldSkipTrainingFollow()) return ''
  return `${snap.session_id}:${snap.course_id}`
})

function clearHide(): void {
  if (!hideTimer) return
  window.clearTimeout(hideTimer)
  hideTimer = 0
}

function closeToast(): void {
  const open = toast
  toast = null
  open?.close()
}

function toastType(phase: 'downloading' | 'ready' | 'error'): 'info' | 'success' | 'error' {
  if (phase === 'ready') return 'success'
  if (phase === 'error') return 'error'
  return 'info'
}

function readyMessage() {
  const ready = bilingualNotifyMessage('training.pack.ready')
  if (!coursePack.failed) return ready
  return joinNotifyMessages([
    ready,
    bilingualNotifyMessage('training.pack.partial', { n: coursePack.failed }),
  ])
}

async function openToast(phase: 'downloading' | 'ready' | 'error'): Promise<void> {
  closeToast()
  const ElNotification = await loadElNotification()
  if (shownPhase !== phase) return
  const type = toastType(phase)
  const icons = { success: Check, error: CircleX, info: Info }
  const Icon = icons[type]
  const message =
    phase === 'downloading'
      ? h(DownloadBody)
      : phase === 'ready'
        ? readyMessage()
        : bilingualNotifyMessage('training.pack.failed')
  const handle = ElNotification({
    message,
    type,
    duration: phase === 'downloading' ? 0 : 3200,
    ...getDefaultElNotificationOptions(),
    icon: h(Icon, { size: 20 }),
    onClose: () => {
      if (toast === handle) toast = null
    },
  })
  toast = handle
}

async function loadPack(): Promise<void> {
  const snap = training.snapshot
  const sessionId = snap.session_id || ''
  const orgId = snap.org_id
  if (!sessionId || orgId == null) {
    listFailed = true
    failCoursePack()
    return
  }
  try {
    const body = await apiRequestJson<{ urls: string[] }>(
      `/api/training/sessions/${encodeURIComponent(sessionId)}/media-pack?org_id=${orgId}`
    )
    listFailed = false
    await runCoursePack(body.urls || [])
  } catch {
    listFailed = true
    failCoursePack()
  }
}

function resumePack(): void {
  if (!token.value || coursePack.phase === 'downloading') return
  if (listFailed) {
    const key = token.value
    resetCoursePack()
    if (!beginCoursePack(key)) return
    void loadPack()
    return
  }
  if (coursePack.failed > 0) void retryFailedCoursePack()
}

watch(
  token,
  (next) => {
    clearHide()
    listFailed = false
    if (!next) {
      stopCourseLan()
      resetCoursePack()
      return
    }
    if (!beginCoursePack(next)) return
    const snap = training.snapshot
    const userId = Number(auth.user?.id)
    if (snap.session_id && snap.org_id != null && userId > 0) {
      startCourseLan({ sessionId: snap.session_id, orgId: snap.org_id, userId })
    }
    void loadPack()
  },
  { immediate: true }
)

watch(
  () => coursePack.phase,
  (phase) => {
    clearHide()
    if (phase === 'downloading') {
      if (shownPhase === 'downloading') return
      shownPhase = 'downloading'
      void openToast('downloading')
      return
    }
    if (phase === 'ready' || phase === 'error') {
      shownPhase = phase
      void openToast(phase)
      hideTimer = window.setTimeout(() => {
        hideTimer = 0
        if (coursePack.phase === phase) coursePack.phase = 'idle'
      }, 3200)
      return
    }
    shownPhase = ''
    closeToast()
  },
  { immediate: true }
)

window.addEventListener('online', resumePack)
onUnmounted(() => {
  clearHide()
  closeToast()
  window.removeEventListener('online', resumePack)
  stopCourseLan()
})
</script>

<template><span hidden /></template>
