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

const notify = useNotifications()
const authStore = useAuthStore()
const savedDiagramsStore = useSavedDiagramsStore()
const open = ref(false)
let stopShareRequest: (() => void) | null = null

const diagramId = computed(() => savedDiagramsStore.activeDiagramId?.trim() || '')

function openShare(): void {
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
  open.value = true
}

onMounted(() => {
  stopShareRequest = eventBus.on('canvas:share_requested', () => {
    openShare()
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
