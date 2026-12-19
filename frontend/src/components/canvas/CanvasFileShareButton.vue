<script setup lang="ts">
/**
 * Host for the File-tab share panel. The visible button lives next to Export.
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'

import CanvasDiagramSharePanel from '@/components/canvas/CanvasDiagramSharePanel.vue'
import { eventBus } from '@/composables/core/useEventBus'
import { useNotifications } from '@/composables/core/useNotifications'
import { useAuthStore } from '@/stores/auth'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { isTeacherOffline } from '@/teacher/runtime'
import { authFetch } from '@/utils/api'

const notify = useNotifications()
const authStore = useAuthStore()
const savedDiagramsStore = useSavedDiagramsStore()
const open = ref(false)
const opening = ref(false)
let stopShareRequest: (() => void) | null = null

const diagramId = computed(() => savedDiagramsStore.activeDiagramId?.trim() || '')

async function openShare(): Promise<void> {
  if (opening.value) return
  if (isTeacherOffline()) {
    notify.warningKey('canvas.share.offline')
    return
  }
  if (!authStore.isAuthenticated) {
    notify.warningKey('canvas.share.needLogin')
    return
  }
  if (!diagramId.value) {
    notify.warningKey('canvas.share.needSave')
    return
  }
  opening.value = true
  try {
    const response = await authFetch(`/api/diagrams/${diagramId.value}/share-link`)
    if (response.status === 404) {
      notify.warningKey('canvas.share.ownerOnly')
      return
    }
    if (!response.ok) {
      notify.errorKey('canvas.share.loadFailed')
      return
    }
    open.value = true
  } finally {
    opening.value = false
  }
}

onMounted(() => {
  stopShareRequest = eventBus.on('canvas:share_requested', () => {
    void openShare()
  })
})

onUnmounted(() => {
  stopShareRequest?.()
  stopShareRequest = null
})
</script>

<template>
  <CanvasDiagramSharePanel
    v-if="diagramId"
    v-model="open"
    :diagram-id="diagramId"
  />
</template>
