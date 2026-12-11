<script setup lang="ts">
/**
 * Teacher handout shell: gallery (sidebar history + diagram cards) and canvas.
 * No login, no MindMate, no model calls.
 */
import { onMounted, shallowRef } from 'vue'
import { useRoute } from 'vue-router'

import { ElConfigProvider } from 'element-plus/es/components/config-provider/index.mjs'
import 'element-plus/es/components/config-provider/style/css'
import type { Language } from 'element-plus/es/locale'

import CanvasLayout from '@/layouts/CanvasLayout.vue'
import MainLayout from '@/layouts/MainLayout.vue'
import { useUIStore } from '@/stores/ui'

import { loadElementPlusLocale } from './i18n'

const route = useRoute()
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
    <CanvasLayout v-if="route.meta.layout === 'canvas'">
      <router-view />
    </CanvasLayout>
    <MainLayout v-else>
      <router-view />
    </MainLayout>
  </ElConfigProvider>
</template>
