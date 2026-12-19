<script setup lang="ts">
/**
 * Open a dedicated diagram share link, then send the viewer to the canvas.
 */
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import I18nText from '@/components/common/I18nText.vue'
import { useMobileDetect } from '@/composables/core/useMobileDetect'
import { authFetch } from '@/utils/api'

const route = useRoute()
const router = useRouter()
const { isMobile } = useMobileDetect()

const status = ref<'loading' | 'forbidden' | 'missing'>('loading')

onMounted(async () => {
  const token = String(route.params.token || '').trim()
  if (!token) {
    status.value = 'missing'
    return
  }
  const response = await authFetch(`/api/diagram-share-links/${encodeURIComponent(token)}/open`, {
    method: 'POST',
  })
  if (response.status === 403) {
    status.value = 'forbidden'
    return
  }
  if (!response.ok) {
    status.value = 'missing'
    return
  }
  const data = (await response.json()) as { diagram_id?: string }
  const diagramId = (data.diagram_id || '').trim()
  if (!diagramId) {
    status.value = 'missing'
    return
  }
  const path = isMobile.value ? '/m/canvas' : '/canvas'
  await router.replace({ path, query: { diagramId } })
})
</script>

<template>
  <div class="flex min-h-[50vh] items-center justify-center p-6 text-center text-sm text-stone-600">
    <p v-if="status === 'loading'"><I18nText k="canvas.share.opening" /></p>
    <p v-else-if="status === 'forbidden'"><I18nText k="canvas.share.openForbidden" /></p>
    <p v-else><I18nText k="canvas.share.openMissing" /></p>
  </div>
</template>
