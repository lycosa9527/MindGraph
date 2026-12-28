import { watch } from 'vue'

import { i18n, localeCatalogRevision } from '@/i18n'

/** The generic settings menu and breadcrumb both render catalog keys. */
export function useOpsNavLabel() {
  watch(
    localeCatalogRevision,
    () => {
      for (const locale of i18n.global.availableLocales) {
        i18n.global.mergeLocaleMessage(locale, {
          'admin.mindagentOps.tab': locale.startsWith('zh') ? 'MindAgent 运维' : 'MindAgent LLMOps',
        })
      }
    },
    { immediate: true, flush: 'sync' }
  )
}
