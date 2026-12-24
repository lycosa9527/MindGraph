/**
 * Teacher handout build. Separate from `npm run build`.
 * Emits one directory; `scripts/inline-teacher-html.mjs` folds it into one HTML file.
 */
import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'
import { readFileSync } from 'fs'
import { dirname, resolve } from 'path'
import AutoImport from 'unplugin-auto-import/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import Components from 'unplugin-vue-components/vite'
import { fileURLToPath } from 'url'
import { type Plugin, defineConfig } from 'vite'

const __dirname = dirname(fileURLToPath(import.meta.url))
const version = readFileSync(resolve(__dirname, '../VERSION'), 'utf-8').trim()
const elementPlusResolver = ElementPlusResolver({ importStyle: 'css' })

const srcRoot = resolve(__dirname, 'src')
const emptyMount = resolve(srcRoot, 'teacher/stubs/EmptyMount.vue')
const tinyPng = resolve(srcRoot, 'teacher/stubs/tiny.png')
const canvasOnly = process.env.TEACHER_CANVAS_ONLY === '1'

/** Exact module ids. Must beat the `@` prefix and tsconfig paths. */
const teacherModuleAliases: Record<string, string> = {
  '@/i18n': resolve(srcRoot, 'teacher/i18n.ts'),
  '@/fonts/promptLanguageFonts': resolve(srcRoot, 'teacher/systemPromptFonts.ts'),
  '@/fonts/diagramCanvasFonts': resolve(srcRoot, 'teacher/systemDiagramFonts.ts'),
  '@/fonts/diagramSpecFonts': resolve(srcRoot, 'teacher/systemDiagramSpecFonts.ts'),
}

/**
 * Signed-in screens the handout never opens. Relative imports are matched too,
 * because `codeSplitting: false` would otherwise paste every dynamic import
 * into the one HTML file. Formulas and diagram export stay.
 */
const teacherCutStubs = new Map<string, string>([
  [resolve(srcRoot, 'router/index.ts'), resolve(srcRoot, 'teacher/router.ts')],
  [
    resolve(srcRoot, 'utils/mindmateSeminarLibrarySave.ts'),
    resolve(srcRoot, 'teacher/stubs/seminarLibrarySave.ts'),
  ],
  [
    resolve(srcRoot, 'utils/mindmateSeminarConsent.ts'),
    resolve(srcRoot, 'teacher/stubs/seminarConsent.ts'),
  ],
  [resolve(srcRoot, 'components/panels/MindmatePanel.vue'), emptyMount],
  [resolve(srcRoot, 'components/panels/DiagramBrainstormPanel.vue'), emptyMount],
  [resolve(srcRoot, 'components/panels/RootConceptModal.vue'), emptyMount],
  [resolve(srcRoot, 'components/auth/ThinkingCoinsModal.vue'), emptyMount],
  [resolve(srcRoot, 'components/training/OctoberUpdateModal.vue'), emptyMount],
  [resolve(srcRoot, 'components/sidebar/AppSidebarAccountFooter.vue'), emptyMount],
  [resolve(srcRoot, 'components/sidebar/ChatHistory.vue'), emptyMount],
  [resolve(srcRoot, 'components/sidebar/LibraryCommentsHistory.vue'), emptyMount],
  [resolve(srcRoot, 'components/sidebar/WorkshopChatHistory.vue'), emptyMount],
  [resolve(srcRoot, 'components/sidebar/ZhiHuiHistory.vue'), emptyMount],
  [resolve(srcRoot, 'assets/mindmate-avatar-lg.png'), tinyPng],
  [resolve(srcRoot, 'assets/mindmate-avatar-md.png'), tinyPng],
  [resolve(srcRoot, 'assets/thinking-coin-icon.png'), tinyPng],
  [resolve(srcRoot, 'assets/seminar/face-chat-hero.jpg'), tinyPng],
  [resolve(srcRoot, 'assets/contact/wecom-cs-qr.png'), tinyPng],
])

if (canvasOnly) {
  teacherCutStubs.set(resolve(srcRoot, 'pages/MindGraphPage.vue'), emptyMount)
  teacherCutStubs.set(resolve(srcRoot, 'layouts/MainLayout.vue'), emptyMount)
  teacherCutStubs.set(resolve(srcRoot, 'components/mindgraph/InternationalLanding.vue'), emptyMount)
  teacherCutStubs.set(resolve(srcRoot, 'components/sidebar/AppSidebar.vue'), emptyMount)
  teacherCutStubs.set(
    resolve(srcRoot, 'teacher/TeacherApp.vue'),
    resolve(srcRoot, 'teacher/CanvasOnlyApp.vue')
  )
  teacherCutStubs.set(
    resolve(srcRoot, 'teacher/router.ts'),
    resolve(srcRoot, 'teacher/canvasRouter.ts')
  )
}

function teacherCutReplacement(source: string, importer: string | undefined): string | null {
  const aliased = teacherModuleAliases[source]
  if (aliased) {
    return aliased
  }
  const cleaned = source.split('?')[0]
  const direct = teacherCutStubs.get(cleaned)
  if (direct) {
    return direct
  }
  let abs: string | null = null
  if (cleaned.startsWith('@/')) {
    abs = resolve(srcRoot, cleaned.slice(2))
  } else if (cleaned.startsWith('.') && importer) {
    abs = resolve(dirname(importer.split('?')[0]), cleaned)
  } else if (cleaned.startsWith('/')) {
    abs = cleaned
  }
  if (!abs) {
    return null
  }
  return (
    teacherCutStubs.get(abs) ??
    teacherCutStubs.get(`${abs}.ts`) ??
    teacherCutStubs.get(`${abs}/index.ts`) ??
    null
  )
}

function teacherSlimModules(): Plugin {
  return {
    name: 'teacher-slim-modules',
    enforce: 'pre',
    resolveId(source, importer) {
      return teacherCutReplacement(source, importer)
    },
  }
}

export default defineConfig({
  base: './',
  publicDir: false,
  plugins: [
    teacherSlimModules(),
    vue({
      template: {
        compilerOptions: {
          isCustomElement: (tag) => tag === 'math-field',
        },
      },
    }),
    tailwindcss(),
    AutoImport({
      dts: false,
      resolvers: [elementPlusResolver],
    }),
    Components({
      dts: false,
      resolvers: [elementPlusResolver],
    }),
  ],
  define: {
    __APP_VERSION__: JSON.stringify(version),
    __BUILD_TIME__: JSON.stringify(Date.now()),
    __DEV_API_ORIGIN__: JSON.stringify(''),
  },
  resolve: {
    tsconfigPaths: true,
    dedupe: ['katex', 'vue', 'vue-demi'],
    alias: [
      {
        find: /^mathlive$/,
        replacement: resolve(__dirname, 'node_modules/mathlive/mathlive.min.mjs'),
      },
      {
        find: /^@\/i18n$/,
        replacement: teacherModuleAliases['@/i18n'],
      },
      {
        find: /^@\/fonts\/promptLanguageFonts$/,
        replacement: teacherModuleAliases['@/fonts/promptLanguageFonts'],
      },
      {
        find: /^@\/fonts\/diagramCanvasFonts$/,
        replacement: teacherModuleAliases['@/fonts/diagramCanvasFonts'],
      },
      {
        find: /^@\/fonts\/diagramSpecFonts$/,
        replacement: teacherModuleAliases['@/fonts/diagramSpecFonts'],
      },
      { find: '@', replacement: resolve(__dirname, 'src') },
      { find: '@data', replacement: resolve(__dirname, '../data') },
    ],
  },
  build: {
    outDir: canvasOnly ? 'dist-teacher-canvas' : 'dist-teacher',
    emptyOutDir: true,
    cssCodeSplit: false,
    assetsInlineLimit: 100_000_000,
    modulePreload: false,
    chunkSizeWarningLimit: 100_000,
    sourcemap: false,
    target: ['es2020', 'chrome87', 'edge88', 'firefox78', 'safari14', 'ios14'],
    cssTarget: 'chrome61',
    rolldownOptions: {
      input: resolve(__dirname, canvasOnly ? 'teacher-canvas.html' : 'teacher.html'),
      output: {
        codeSplitting: false,
      },
    },
  },
})
