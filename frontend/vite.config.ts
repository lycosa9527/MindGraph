import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'
import { existsSync, readFileSync, readdirSync, rmSync } from 'fs'
import { homedir } from 'os'
import { dirname, join, resolve } from 'path'
import { visualizer } from 'rollup-plugin-visualizer'
import AutoImport from 'unplugin-auto-import/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import Components from 'unplugin-vue-components/vite'
import { fileURLToPath } from 'url'
import { type Plugin, defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

import { pdfjsStaticAssetsPlugin } from './vite/pdfjsStaticAssetsPlugin.ts'

const __dirname = dirname(fileURLToPath(import.meta.url))

/** True when the project lives on a Windows drive mounted into WSL (`/mnt/c`, …). */
function isWslWindowsMount(projectRoot: string): boolean {
  return process.platform === 'linux' && projectRoot.startsWith('/mnt/')
}

/** WSL projects on /mnt/c often hit EACCES when Vite renames deps_temp → deps under node_modules/.vite. */
function resolveCacheDir(projectRoot: string): string {
  const override = process.env.VITE_CACHE_DIR?.trim()
  if (override) {
    return resolve(override)
  }
  if (isWslWindowsMount(projectRoot)) {
    return join(homedir(), '.cache', 'mindgraph-vite')
  }
  return join(projectRoot, 'node_modules', '.vite')
}

/**
 * Vite's prepare-out-dir uses `rmSync` without retries. On WSL `/mnt/*` (drvfs), deleting
 * large public asset trees often fails with ENOTEMPTY.
 * Empty child-by-child with Node maxRetries instead, and skip Vite's emptyOutDir on those mounts.
 */
function emptyDirWithRetry(dir: string): void {
  if (!existsSync(dir)) {
    return
  }
  for (const name of readdirSync(dir)) {
    rmSync(resolve(dir, name), {
      recursive: true,
      force: true,
      maxRetries: 10,
      retryDelay: 50,
    })
  }
}

function wslSafeEmptyOutDirPlugin(projectRoot: string, outDir: string): Plugin {
  const absOutDir = resolve(projectRoot, outDir)
  return {
    name: 'mindgraph-wsl-safe-empty-out-dir',
    apply: 'build',
    enforce: 'pre',
    buildStart() {
      if (!isWslWindowsMount(projectRoot)) {
        return
      }
      emptyDirWithRetry(absOutDir)
    },
  }
}

const cacheDir = resolveCacheDir(__dirname)
const onWslWindowsMount = isWslWindowsMount(__dirname)
const buildOutDir = 'dist'

const devPort = Number(process.env.PORT) || 41732
const devHost = process.env.VITE_HOST || '0.0.0.0'

/**
 * HMR WebSocket target. With `host: 0.0.0.0`, Vite 8 still injects `ws://0.0.0.0`
 * unless `server.hmr.host` is set — browsers cannot connect and updates never apply.
 * Same-machine dev: defaults to localhost. LAN/phone testing: set `VITE_HMR_HOST`.
 */
function resolveHmrConfig(host: string | boolean) {
  const explicitHost = process.env.VITE_HMR_HOST?.trim()
  const explicitPort = process.env.VITE_HMR_PORT?.trim()
  const explicitClientPort = process.env.VITE_HMR_CLIENT_PORT?.trim()
  if (explicitHost || explicitPort || explicitClientPort) {
    return {
      ...(explicitHost ? { host: explicitHost } : {}),
      ...(explicitPort ? { port: Number(explicitPort) } : {}),
      ...(explicitClientPort ? { clientPort: Number(explicitClientPort) } : {}),
    }
  }
  const bindAll = host === true || host === 'true' || host === '0.0.0.0' || host === '::'
  if (!bindAll) {
    return undefined
  }
  // Do not pin the port. strictPort is off, so a busy 41732 moves to the
  // next port; a hardcoded HMR port would keep the browser on the old server.
  return {
    host: 'localhost',
  }
}

/** WSL edits on `/mnt/c` from Windows apps do not emit inotify events without polling. */
function resolveWatchConfig(projectRoot: string) {
  const flag = process.env.VITE_USE_POLLING?.trim().toLowerCase()
  const explicit = flag === '1' || flag === 'true'
  const onWslWindowsMount = process.platform === 'linux' && projectRoot.startsWith('/mnt/')
  if (!explicit && !onWslWindowsMount) {
    return undefined
  }
  const interval = Number(process.env.VITE_POLL_INTERVAL)
  return {
    usePolling: true,
    interval: Number.isFinite(interval) && interval > 0 ? interval : 1000,
  }
}

const devHmr = resolveHmrConfig(devHost)
const devWatch = resolveWatchConfig(__dirname)
const isPwaDev = process.env.VITE_PWA_DEV === '1'

/**
 * Precache icons only. The HTML shell must stay on the network: FastAPI stamps a
 * per-request CSP nonce and, when the online library is on, the TCPlayer hosts.
 * A precached index.html freezes that header, so playback keeps the policy from
 * the service-worker install.
 */
const PWA_PRECACHE_GLOB_PATTERNS = [
  '**/*.{ico,png,svg,webmanifest}',
  'favicon.svg',
  'robots.txt',
  'apple-touch-icon.png',
  'pwa-*.png',
]

/** Cache hashed bundles after first network fetch (offline repeat visits). */
const PWA_RUNTIME_CACHING = [
  {
    urlPattern: /^\/assets\//,
    handler: 'CacheFirst' as const,
    options: {
      cacheName: 'mindgraph-assets',
      expiration: {
        maxEntries: 500,
        maxAgeSeconds: 60 * 60 * 24 * 365,
      },
      cacheableResponse: {
        statuses: [0, 200],
      },
    },
  },
  {
    urlPattern: /^\/gallery\//,
    handler: 'CacheFirst' as const,
    options: {
      cacheName: 'mindgraph-gallery',
      expiration: {
        maxEntries: 100,
        maxAgeSeconds: 60 * 60 * 24 * 30,
      },
      cacheableResponse: {
        statuses: [0, 200],
      },
    },
  },
]

// Read version from VERSION file (single source of truth)
const version = readFileSync(resolve(__dirname, '../VERSION'), 'utf-8').trim()

// Get backend host from environment variable (for WSL/remote scenarios)
// Default to localhost for normal development
// For WSL: Use Windows host IP (e.g., VITE_BACKEND_HOST=http://172.x.x.x:9527)
const backendHost = process.env.VITE_BACKEND_HOST || 'http://localhost:9527'
const backendHostWs = backendHost.replace('http://', 'ws://').replace('https://', 'wss://')
/** Origin header sent to the API on proxied WebSocket upgrades (Host must align; see node-http-proxy + changeOrigin). */
const backendOrigin = backendHost.replace(/\/$/, '')

const elementPlusResolver = ElementPlusResolver({
  importStyle: 'css',
})

/**
 * tcplayer.js ships Tencent's js-armor loader, which resolves global names with
 * direct `eval(symbols[i])`. Rolldown warns on that call. Indirect eval still
 * reads globals (`Array`, `String`, `parseInt`) and does not see this function's
 * locals, which the loader does not ask for.
 */
function tcplayerIndirectEvalPlugin(): Plugin {
  const directEval = 'eval(symbols[i])'
  const indirectEval = '(0,eval)(symbols[i])'
  return {
    name: 'tcplayer-indirect-eval',
    enforce: 'pre',
    transform(code, id) {
      const normalizedId = id.replaceAll('\\', '/')
      if (!normalizedId.includes('/tcplayer.js/dist/tcplayer') || !code.includes(directEval)) {
        return null
      }
      return { code: code.replaceAll(directEval, indirectEval), map: null }
    },
  }
}

/** pdfjs-dist loads its worker via `import(this.workerSrc)`; Vite needs `@vite-ignore` on that call. */
function pdfjsViteIgnoreDynamicImportPlugin(): Plugin {
  const workerImportPattern = /import\(\s*\/\*webpackIgnore:\s*true\*\/\s*this\.workerSrc\s*\)/g
  const workerImportReplacement =
    'import(/* webpackIgnore: true */ /* @vite-ignore */ this.workerSrc)'
  const pdfEntryIdPattern = /pdfjs-dist[/\\].*[/\\]pdf\.mjs(?:$|\?)/

  return {
    name: 'pdfjs-vite-ignore-dynamic-import',
    transform(code, id) {
      if (!pdfEntryIdPattern.test(id) || !code.includes('this.workerSrc')) {
        return null
      }
      const next = code.replace(workerImportPattern, workerImportReplacement)
      if (next === code) {
        return null
      }
      return { code: next, map: null }
    },
  }
}

/** Packed mascots live on COS. Do not serve git WebPs from /training/roles/. */
function denyStaticTrainingRolesPlugin(): Plugin {
  return {
    name: 'mindgraph-deny-static-training-roles',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const path = (req.url || '').split('?')[0]
        if (!path.startsWith('/training/roles/')) {
          next()
          return
        }
        res.statusCode = 404
        res.setHeader('Content-Type', 'text/plain; charset=utf-8')
        res.end('Training roles load from /api/training/assets/roles/')
      })
    },
  }
}

/** Dev-only: inject WSL/custom API origin into CSP when VITE_BACKEND_HOST is not localhost:9527. */
function devCspConnectSrcPlugin(apiOrigin: string): Plugin {
  return {
    name: 'mindgraph-dev-csp-connect-src',
    apply: 'serve',
    transformIndexHtml(html) {
      if (
        apiOrigin === 'http://localhost:9527' ||
        apiOrigin === 'http://127.0.0.1:9527' ||
        html.includes(apiOrigin)
      ) {
        return html
      }
      let updated = html.replace(/connect-src ([^;]+)/, `connect-src $1 ${apiOrigin}`)
      if (html.includes('media-src')) {
        updated = updated.replace(/media-src ([^;]+)/, `media-src $1 ${apiOrigin}`)
      }
      return updated
    },
  }
}

export default defineConfig({
  cacheDir,
  optimizeDeps: {
    // The default scan is every HTML file except dist/. dist-teacher holds the
    // inlined teacher build (~8MB). Rolldown fails to parse that bundle and
    // then skips pre-bundling for the dev server.
    entries: ['index.html', 'teacher.html', 'teacher-canvas.html', 'public/**/*.html'],
    include: [
      'markdown-it',
      '@vscode/markdown-it-katex',
      'katex',
      'katex/contrib/mhchem',
      'dompurify',
      '@lucide/vue',
      '@tanstack/vue-query',
      '@vueuse/core',
      'vue-demi',
      // pauseTracking/resetTracking live on @vue/reactivity, not the vue entry.
      // Prebundle so the first canvas load does not 504 "Outdated Optimize Dep".
      '@vue/reactivity',
      'pdfjs-dist',
      // Vue Flow is only imported from lazy canvas routes. Without include,
      // Vite rediscovers it on first /training or /canvas load and 504s
      // "Outdated Optimize Dep", which then fails the route dynamic import.
      '@vue-flow/core',
      '@vue-flow/background',
      '@vue-flow/minimap',
      // Learning Space deadline field. Without this, the first /learning-space
      // visit discovers the date-picker CSS, then Vite reloads the whole page.
      'element-plus/es/components/date-picker/style/css',
    ],
    // 插入公式: do not prebundle mathlive into .vite/deps/mathlive.js — that
    // URL 404s/504s when the dep cache is stale (WSL /mnt vs ~/src).
    exclude: ['mathlive'],
    rolldownOptions: {
      plugins: [pdfjsViteIgnoreDynamicImportPlugin()],
    },
  },
  plugins: [
    tcplayerIndirectEvalPlugin(),
    pdfjsStaticAssetsPlugin(),
    wslSafeEmptyOutDirPlugin(__dirname, buildOutDir),
    denyStaticTrainingRolesPlugin(),
    devCspConnectSrcPlugin(backendOrigin),
    vue({
      template: {
        compilerOptions: {
          isCustomElement: (tag) => tag === 'math-field',
        },
      },
    }),
    tailwindcss(),
    AutoImport({
      dts: 'src/auto-imports.d.ts',
      resolvers: [elementPlusResolver],
    }),
    Components({
      dts: 'src/components.d.ts',
      resolvers: [elementPlusResolver],
    }),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg', 'robots.txt', 'apple-touch-icon.png'],
      manifest: {
        name: 'MindGraph',
        short_name: 'MindGraph',
        description: 'AI-powered mind mapping and teaching platform',
        lang: 'en',
        dir: 'ltr',
        theme_color: '#1c1917',
        background_color: '#1c1917',
        display: 'standalone',
        display_override: ['standalone', 'minimal-ui'],
        orientation: 'any',
        prefer_related_applications: false,
        categories: ['education', 'productivity'],
        start_url: '/',
        scope: '/',
        id: '/',
        icons: [
          {
            src: 'pwa-192x192.png',
            sizes: '192x192',
            type: 'image/png',
            purpose: 'any',
          },
          {
            src: 'pwa-512x512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'any',
          },
          {
            src: 'pwa-512x512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'maskable',
          },
        ],
      },
      workbox: {
        globPatterns: isPwaDev ? [] : PWA_PRECACHE_GLOB_PATTERNS,
        // Sidebar quote pools are fetched on demand after login (locale-specific).
        globIgnores: [
          '**/sidebar-quotes-*',
          '**/training/roles/**',
          '**/stats.html',
          '**/pdfjs/**',
        ],
        // Plugin default is index.html, which calls createHandlerBoundToURL and
        // throws non-precached-url because the shell is not precached. Client
        // routes stay on the network so FastAPI can stamp a fresh CSP nonce.
        navigateFallback: null,
        maximumFileSizeToCacheInBytes: 5 * 1024 * 1024,
        runtimeCaching: isPwaDev ? undefined : PWA_RUNTIME_CACHING,
      },
      devOptions: {
        enabled: isPwaDev,
        suppressWarnings: isPwaDev,
      },
    }),
    ...(process.env.ANALYZE === '1'
      ? [
          visualizer({
            filename: 'dist/stats.html',
            gzipSize: true,
            open: true,
          }),
        ]
      : []),
  ],
  define: {
    __APP_VERSION__: JSON.stringify(version),
    __BUILD_TIME__: JSON.stringify(Date.now()),
    __DEV_API_ORIGIN__: JSON.stringify(
      process.env.NODE_ENV === 'production' ? '' : backendHost.replace(/\/$/, '')
    ),
  },
  resolve: {
    // tsconfig `paths` for TS/JS; explicit `@` alias still required for CSS @import in SFCs
    // (Tailwind generate / enhanced-resolve does not resolve tsconfigPaths for those).
    tsconfigPaths: true,
    // One KaTeX instance so `katex/contrib/mhchem` registers `\ce` on the same copy used by @vscode/markdown-it-katex.
    dedupe: ['katex', 'vue', 'vue-demi'],
    alias: [
      // Exact bare specifier only — `mathlive/fonts.css` must keep working.
      {
        find: /^mathlive$/,
        replacement: resolve(__dirname, 'node_modules/mathlive/mathlive.min.mjs'),
      },
      { find: '@', replacement: resolve(__dirname, 'src') },
      { find: '@data', replacement: resolve(__dirname, '../data') },
    ],
  },
  server: {
    // Use 41732+ to avoid ip_unprivileged_port_start (often 32768 on WSL); override with PORT=3000 npm run dev
    port: devPort,
    // 0.0.0.0: Vite prints Local + several Network URLs on WSL (LAN IP + 172.x Docker/Hyper-V bridges).
    // - Browser on same Windows host: prefer http://localhost:41732 (auto-forward to WSL2 on recent Windows).
    // - Phone / another PC on Wi‑Fi: use the real LAN line (e.g. http://192.168.x.x:41732), not the 172.* bridges.
    //   Set VITE_HMR_HOST to that LAN IP so the HMR WebSocket matches the page origin.
    host: devHost,
    strictPort: false,
    ...(devHmr ? { hmr: devHmr } : {}),
    ...(devWatch ? { watch: devWatch } : {}),
    proxy: {
      '/api': {
        target: backendHost,
        changeOrigin: true,
        // Workshop chat + canvas-asr + voice-notes: browser opens ws(s)://dev-host/api/ws/...
        ws: true,
        // Long-lived WS/SSE: avoid proxy closing idle connections too eagerly
        timeout: 0,
        proxyTimeout: 0,
        configure: (proxy) => {
          proxy.on('error', (err: NodeJS.ErrnoException) => {
            const code = err?.code
            if (code === 'ECONNABORTED' || code === 'ECONNRESET' || code === 'EPIPE') {
              return
            }
            console.error('[vite proxy /api]', err)
          })
          // changeOrigin does not rewrite Origin on WS upgrades (http-proxy). LAN pages send
          // Origin: http://192.168.x.x:41732 while the upstream target is localhost:9527 — some
          // stacks treat that as a mismatch. Align Origin with the API base URL.
          proxy.on('proxyReqWs', (proxyReq, _req, socket) => {
            proxyReq.setHeader('origin', backendOrigin)
            socket.on('error', () => {
              /* peer closed during WebSocket upgrade or teardown */
            })
          })
        },
      },
      '/thinking_mode': {
        target: backendHost,
        changeOrigin: true,
        timeout: 0, // SSE streams: prevent proxy from buffering/closing long-lived connections
      },
      '/ws': {
        target: backendHostWs,
        changeOrigin: true,
        ws: true,
        configure: (proxy) => {
          proxy.on('proxyReqWs', (proxyReq, _req, socket) => {
            proxyReq.setHeader('origin', backendOrigin)
            socket.on('error', () => {
              /* same Origin alignment as /api WS proxy */
            })
          })
        },
      },
      '/static': {
        target: backendHost,
        changeOrigin: true,
      },
      '/health': {
        target: backendHost,
        changeOrigin: true,
      },
      '/sso': {
        target: backendHost,
        changeOrigin: true,
      },
      '/loginByXz': {
        target: backendHost,
        changeOrigin: true,
      },
      '^/c/': {
        target: backendHost,
        changeOrigin: true,
      },
    },
  },
  build: {
    // Vite 8 default is 2026 baseline (chrome111 / safari16.4). School WeChat /
    // older iOS WebViews need a lower JS floor. Oxc still cannot rewrite
    // pdfjs-dist reads Iterator.prototype; see iteratorGlobalStub.ts.
    target: ['es2020', 'chrome87', 'edge88', 'firefox78', 'safari14', 'ios14'],
    // WeChat Android WebView rejects #RGBA; Vite documents chrome61 for CSS.
    cssTarget: 'chrome61',
    outDir: buildOutDir,
    // On WSL `/mnt/*`, Vite's emptyOutDir hits ENOTEMPTY on large public trees.
    // mindgraph-wsl-safe-empty-out-dir handles cleanup with retries instead.
    emptyOutDir: !onWslWindowsMount,
    sourcemap: process.env.SOURCEMAP === '1' ? true : false,
    // Vite’s default 500 kB is aggressive for feature-rich SPAs; 1000 kB is a
    // practical bar once vendors are split (below). Revisit if a single chunk
    // still exceeds this — prefer tighter codeSplitting groups over raising the limit.
    chunkSizeWarningLimit: 1000,
    rolldownOptions: {
      onwarn(warning, defaultHandler) {
        // @tailwindcss/vite transforms CSS chunks without emitting sourcemaps;
        // the resulting SOURCEMAP_BROKEN noise is cosmetic — suppress it.
        if (warning.plugin === '@tailwindcss/vite:generate:build') return
        defaultHandler(warning)
      },
      output: {
        /**
         * App routes already use dynamic import() (see `src/router/index.ts`).
         * Groups isolate large non-EP `node_modules` for caching. Element Plus,
         * echarts, jspdf, and @vue-flow are NOT force-chunked: naming them via
         * manual splits caused Rolldown to static-import those chunks from the
         * entry for sharing. EP loads via deep ESM + deferred overlays
         * (`notifications.ts`); vue-flow stays with DiagramCanvas.
         * No catch-all `node_modules` group (would fight route-level splitting).
         */
        codeSplitting: {
          groups: [
            {
              name: 'vendor-ep-icons',
              test: /node_modules[\\/]@element-plus[\\/]icons-vue/,
              priority: 30,
            },
            { name: 'vendor-chartjs', test: /node_modules[\\/]chart\.js/, priority: 25 },
            { name: 'vendor-lucide', test: /node_modules[\\/]@lucide[\\/]vue/, priority: 25 },
            { name: 'vendor-katex', test: /node_modules[\\/]katex/, priority: 25 },
            {
              name: 'vendor-highlight',
              test: /node_modules[\\/]highlight\.js/,
              priority: 25,
            },
            { name: 'vendor-mathlive', test: /node_modules[\\/]mathlive/, priority: 25 },
            {
              name: 'vendor-markdown',
              test: /node_modules[\\/](markdown-it|@vscode[\\/]markdown-it-katex|dompurify)/,
              priority: 25,
            },
            {
              name: 'vendor-html-to-image',
              test: /node_modules[\\/]html-to-image/,
              priority: 25,
            },
            {
              name: 'vendor-i18n',
              test: /node_modules[\\/](vue-i18n|@intlify)/,
              priority: 25,
            },
            { name: 'vendor-vueuse', test: /node_modules[\\/]@vueuse/, priority: 25 },
            { name: 'vendor-tanstack', test: /node_modules[\\/]@tanstack/, priority: 25 },
            {
              name: 'vendor-keyboard',
              // Exclude simple-keyboard-layouts (loaded with locale layouts separately).
              test: /node_modules[\\/]simple-keyboard([\\/]|$)/,
              priority: 25,
            },
          ],
        },
      },
    },
  },
})
