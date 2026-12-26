<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'

import { useLanguage } from '@/composables'

/** Publish form previews diagrams on the editor canvas. Load it only while open. */
const PublishShowcaseModal = defineAsyncComponent(
  () => import('@/components/showcase/PublishShowcaseModal.vue')
)

const { t } = useLanguage()
const showModal = ref(false)

const hint = computed(() => String(t('admin.showcase.proxyIntro')))
</script>

<template>
  <div class="space-y-4 rounded-xl border border-[#e3edfa] bg-white p-6">
    <p class="text-sm text-[#4c6285]">
      {{ hint }}
    </p>
    <button
      type="button"
      class="rounded-md bg-[#1b6be3] px-5 py-2.5 text-sm font-medium text-white hover:bg-[#247aeb]"
      @click="showModal = true"
    >
      <I18nText k="admin.showcase.openProxyForm" />
    </button>
    <PublishShowcaseModal
      v-if="showModal"
      v-model:visible="showModal"
      proxy-mode
      @success="showModal = false"
    />
  </div>
</template>
