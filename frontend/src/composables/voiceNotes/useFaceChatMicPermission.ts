/**
 * Probe and request the current-device microphone for the face-chat ready screen.
 * A successful request stops the probe stream immediately; recording starts later.
 */
import { onMounted, onUnmounted, ref } from 'vue'

import {
  type FaceChatMicPermission,
  normalizeFaceChatMicPermission,
} from '@/utils/faceChatMicPermission'

function mediaSupported(): boolean {
  return Boolean(navigator.mediaDevices?.getUserMedia)
}

async function queryPermission(): Promise<FaceChatMicPermission> {
  const supported = mediaSupported()
  if (!supported) return 'unsupported'
  const permissions = navigator.permissions
  if (!permissions?.query) return 'prompt'
  try {
    const status = await permissions.query({ name: 'microphone' as PermissionName })
    return normalizeFaceChatMicPermission(status.state, true)
  } catch {
    return 'prompt'
  }
}

export function useFaceChatMicPermission() {
  const state = ref<FaceChatMicPermission>(mediaSupported() ? 'prompt' : 'unsupported')
  const requesting = ref(false)
  let permissionStatus: PermissionStatus | null = null

  function applyStatus(next: FaceChatMicPermission): void {
    state.value = next
  }

  function onPermissionChange(): void {
    if (!permissionStatus) return
    applyStatus(normalizeFaceChatMicPermission(permissionStatus.state, mediaSupported()))
  }

  async function refresh(): Promise<void> {
    applyStatus(await queryPermission())
  }

  async function request(): Promise<boolean> {
    if (!mediaSupported()) {
      applyStatus('unsupported')
      return false
    }
    if (state.value === 'granted') return true
    requesting.value = true
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      stream.getTracks().forEach((track) => track.stop())
      applyStatus('granted')
      return true
    } catch {
      const next = await queryPermission()
      applyStatus(next === 'granted' ? 'denied' : next)
      return false
    } finally {
      requesting.value = false
    }
  }

  onMounted(() => {
    void refresh().then(async () => {
      const permissions = navigator.permissions
      if (!permissions?.query) return
      try {
        permissionStatus = await permissions.query({ name: 'microphone' as PermissionName })
        permissionStatus.addEventListener('change', onPermissionChange)
      } catch {
        permissionStatus = null
      }
    })
  })

  onUnmounted(() => {
    permissionStatus?.removeEventListener('change', onPermissionChange)
    permissionStatus = null
  })

  return {
    state,
    requesting,
    refresh,
    request,
  }
}
