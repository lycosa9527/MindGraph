/**
 * MindGraph Vue 3 Application Entry Point
 */
import { createApp } from 'vue'

import { createPinia } from 'pinia'

import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { registerSW } from 'virtual:pwa-register'

import { preloadMarkdownRendererForRoute } from '@/composables/core/useMarkdown'
import { useAuthStore } from '@/stores/auth'

import App from './App.vue'
import './fonts/eagerFonts'
import { htmlLangForLocale, i18n, loadLocaleMessages, syncI18nLocale } from './i18n'
import type { LocaleCode } from './i18n/locales'
import { isUiLocale } from './i18n/locales'
import router from './router'
import { useUIStore } from './stores/ui'
// Styles
import './styles/arkweb.css'
import './styles/index.css'
import './styles/training-mark-bar.css'
import './styles/training-stone-menu.css'
import './styles/training-stone-popper.css'
import { setAppQueryClient } from './utils/appQueryClient'
import { installArkWebDocumentClass, installVisualViewportCssVars } from './utils/arkWebClient'
import { isGuestAuthPath } from './utils/authRedirect'
import { isMindgraphHeadlessExportSurface } from './utils/headlessExportSession'
import { installCsrfFetchInterceptor } from './utils/installCsrfFetchInterceptor'
import { installFrontendErrorReporting } from './utils/installFrontendErrorReporting'
import { installIteratorGlobalStub } from './utils/iteratorGlobalStub'
import { installModalTwoFingerScroll } from './utils/modalTwoFingerScroll'
import { syncOfficeEmbedFromSearch } from './utils/officeEmbed'
import { bindPwaInstallListeners } from './utils/pwaInstall'
import { reloadForStaleChunk } from './utils/staleChunkReload'
import { captureReferrerFromSearch } from './utils/thinkingCoinReferrer'
import { persistUiLanguageCookie } from './utils/uiLanguageCookie'

captureReferrerFromSearch()

// pdfjs-dist reads Iterator.prototype.join; classic pwa-install-early.js also
// installs this before any module.
installIteratorGlobalStub()

installArkWebDocumentClass()
installVisualViewportCssVars()

// Office Word task-pane / ?embed=word-addin → desktop layout before first paint.
syncOfficeEmbedFromSearch()

// Attach X-CSRF-Token to same-origin mutations before any request is made.
installCsrfFetchInterceptor()

// Two-finger swipe scrolls long dialogs (one finger stays tap / native pan).
installModalTwoFingerScroll()

const pwaDevEnabled = import.meta.env.VITE_PWA_DEV === '1'
const headlessExportBoot = isMindgraphHeadlessExportSurface()

if (!headlessExportBoot && (import.meta.env.PROD || pwaDevEnabled)) {
  registerSW({
    immediate: true,
    onNeedRefresh() {
      window.location.reload()
    },
  })
}
if (!headlessExportBoot) {
  bindPwaInstallListeners()
}

async function bootstrap(): Promise<void> {
  const app = createApp(App)

  const pinia = createPinia()
  app.use(pinia)

  const authStore = useAuthStore()
  const uiStore = useUIStore()

  let bootstrapLang: LocaleCode
  if (authStore.user?.uiLanguage && isUiLocale(authStore.user.uiLanguage)) {
    bootstrapLang = authStore.user.uiLanguage
  } else if (typeof window !== 'undefined' && isGuestAuthPath(window.location.pathname)) {
    uiStore.syncGuestLocaleFromBrowser()
    bootstrapLang = uiStore.language
  } else {
    bootstrapLang = uiStore.language
  }

  await syncI18nLocale(bootstrapLang)
  if (uiStore.bilingualUiEnabled && uiStore.presenterUiLocale !== bootstrapLang) {
    await loadLocaleMessages(uiStore.presenterUiLocale).catch(() => undefined)
  }
  if (uiStore.language !== bootstrapLang) {
    uiStore.language = bootstrapLang
    document.documentElement.lang = htmlLangForLocale(bootstrapLang)
  }
  persistUiLanguageCookie(bootstrapLang)

  app.use(i18n)

  // Install Router
  app.use(router)

  // Install Vue Query
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 60 * 1000,
        gcTime: 30 * 60 * 1000,
        retry: 1,
        refetchOnWindowFocus: false,
      },
    },
  })
  setAppQueryClient(queryClient)
  app.use(VueQueryPlugin, { queryClient })

  installFrontendErrorReporting(app)

  router.onError((error) => {
    reloadForStaleChunk(error)
  })

  // Avoid flashing DefaultLayout on `/` before the guard redirects (e.g. to `/mindmate`).
  // Element Plus overlay CSS/JS loads on first notify / message-box (see notifications.ts).
  await router.isReady()
  preloadMarkdownRendererForRoute(router.currentRoute.value.path)
  app.mount('#app')
}

function showBootstrapFailureFallback(error: unknown): void {
  console.error('[bootstrap] Failed to start application:', error)
  const root = document.getElementById('app')
  if (!root) {
    return
  }
  root.innerHTML = ''
  const wrap = document.createElement('div')
  wrap.setAttribute(
    'style',
    'font-family:system-ui,sans-serif;max-width:28rem;margin:3rem auto;padding:0 1rem;line-height:1.5;color:#1c1917'
  )
  const title = document.createElement('p')
  title.textContent = 'The app could not start. Check your connection and try again.'
  const btn = document.createElement('button')
  btn.type = 'button'
  btn.textContent = 'Reload'
  btn.setAttribute(
    'style',
    'margin-top:1rem;padding:0.5rem 1rem;cursor:pointer;font:inherit;border:1px solid #78716c;border-radius:6px;background:#fafaf9'
  )
  btn.addEventListener('click', () => {
    window.location.reload()
  })
  wrap.appendChild(title)
  wrap.appendChild(btn)
  root.appendChild(wrap)
}

void bootstrap().catch(showBootstrapFailureFallback)
