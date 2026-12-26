/**
 * Teacher handout entry. One HTML file, gallery + canvas, IndexedDB history.
 */
import { createApp } from 'vue'

import { createPinia } from 'pinia'

import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'

import { htmlLangForLocale, i18n, syncI18nLocale } from '@/i18n'
import { useUIStore } from '@/stores/ui'
import '@/styles/arkweb.css'
import '@/styles/index.css'
import { setAppQueryClient } from '@/utils/appQueryClient'
import { installArkWebDocumentClass, installVisualViewportCssVars } from '@/utils/arkWebClient'
import { installIteratorGlobalStub } from '@/utils/iteratorGlobalStub'

import TeacherApp from './TeacherApp.vue'
import { applyTeacherBootPage } from './applyBootPage'
import { teacherBootUiLocale } from './bootPage'
import { installTeacherFetch } from './installFetch'
import { teacherRouter } from './router'
import { enableTeacherOffline } from './runtime'
import { seedTeacherSession } from './session'
import './system-fonts.css'

enableTeacherOffline()
installTeacherFetch()
seedTeacherSession()
installIteratorGlobalStub()
installArkWebDocumentClass()
installVisualViewportCssVars()

async function bootstrap(): Promise<void> {
  const app = createApp(TeacherApp)
  const pinia = createPinia()
  app.use(pinia)

  const locale = teacherBootUiLocale()
  await syncI18nLocale(locale)
  document.documentElement.lang = htmlLangForLocale(locale)
  useUIStore().setLanguage(locale)
  app.use(i18n)
  await applyTeacherBootPage()
  app.use(teacherRouter)

  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: 0,
        refetchOnWindowFocus: false,
      },
    },
  })
  setAppQueryClient(queryClient)
  app.use(VueQueryPlugin, { queryClient })

  await teacherRouter.isReady()
  app.mount('#app')
}

void bootstrap()
