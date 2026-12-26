<script setup lang="ts">
/**
 * Canvas-only teacher page. Gallery, sidebar, and landing stay out.
 */
import { onMounted, shallowRef } from 'vue'

import { ElConfigProvider } from 'element-plus/es/components/config-provider/index.mjs'
import 'element-plus/es/components/config-provider/style/css'
import type { Language } from 'element-plus/es/locale'

import CanvasLayout from '@/layouts/CanvasLayout.vue'
import { useUIStore } from '@/stores/ui'

import { loadElementPlusLocale } from './i18n'

const uiStore = useUIStore()
const elLocale = shallowRef<Language | undefined>(undefined)

onMounted(() => {
  void loadElementPlusLocale(uiStore.language).then((locale) => {
    elLocale.value = locale
  })
})
</script>

<template>
  <ElConfigProvider :locale="elLocale">
    <CanvasLayout>
      <router-view />
    </CanvasLayout>
  </ElConfigProvider>
</template>
