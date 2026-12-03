/**
 * Ensure the committed PDF.js worker matches the installed pdfjs-dist build.
 * CMaps, standard fonts, WASM, and ICC profiles are not committed. The Vite
 * plugin serves them from pdfjs-dist, and preview passes those URLs into
 * getDocument. A missing CMap is what paints Chinese text as dots.
 */
import { createHash } from 'node:crypto'
import { existsSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const versionFile = join(root, 'public', 'pdf.worker.version')
const workerMjs = join(root, 'public', 'pdf.worker.min.mjs')
const packagedWorker = join(root, 'node_modules', 'pdfjs-dist', 'build', 'pdf.worker.min.mjs')
const packagedPackageJson = join(root, 'node_modules', 'pdfjs-dist', 'package.json')
const packageJson = join(root, 'package.json')

const retiredPublicPaths = [
  join(root, 'public', 'pdf.worker.min.js'),
  join(root, 'public', 'pdfjs'),
  join(root, 'public', 'cmaps'),
]

function fail(message: string): never {
  console.error(message)
  process.exit(1)
}

const retiredFound = retiredPublicPaths.filter((path) => existsSync(path))
if (retiredFound.length > 0) {
  fail(
    `Retired PDF.js files are still under frontend/public:\n${retiredFound
      .map((path) => `  ${path}`)
      .join('\n')}`
  )
}

const expected = readFileSync(versionFile, 'utf8').trim()
const pkg = JSON.parse(readFileSync(packageJson, 'utf8')) as {
  dependencies?: Record<string, string>
}
const dep = pkg.dependencies?.['pdfjs-dist'] ?? ''
const depVersion = dep.replace(/^[^\d]*/, '')
const pinnedVersion = expected.replace(/^pdfjs-dist@/, '')

if (!pinnedVersion || !depVersion.startsWith(pinnedVersion)) {
  fail(`pdf.worker.version (${expected}) does not match package.json pdfjs-dist (${dep})`)
}

if (!existsSync(packagedWorker) || !existsSync(packagedPackageJson)) {
  fail('Installed pdfjs-dist worker is missing. Run npm ci in frontend/.')
}

const installed = JSON.parse(readFileSync(packagedPackageJson, 'utf8')) as { version?: string }
if (installed.version !== pinnedVersion) {
  fail(
    `pdf.worker.version (${expected}) does not match installed pdfjs-dist (${installed.version ?? 'missing'})`
  )
}

function sha256(path: string): string {
  return createHash('sha256').update(readFileSync(path)).digest('hex')
}

if (sha256(workerMjs) !== sha256(packagedWorker)) {
  fail('public/pdf.worker.min.mjs does not match node_modules/pdfjs-dist/build/pdf.worker.min.mjs')
}

const documentSource = readFileSync(join(root, 'src', 'utils', 'pdfjsDocument.ts'), 'utf8')
const factorySource = readFileSync(join(root, 'src', 'utils', 'pdfjsFactoryUrls.ts'), 'utf8')
const pluginSource = readFileSync(join(root, 'vite', 'pdfjsStaticAssetsPlugin.ts'), 'utf8')
if (!documentSource.includes('pdfjsFactoryUrls(')) {
  fail('pdfjsDocument.ts must pass pdfjsFactoryUrls into getDocument')
}
if (/import\s+\{[^}]*\}\s+from\s+['"]pdfjs-dist['"]/.test(documentSource)) {
  fail('pdfjsDocument.ts must dynamic-import pdfjs-dist')
}
for (const token of ['cMapUrl', 'cMapPacked', 'standardFontDataUrl', 'wasmUrl', 'iccUrl']) {
  if (!factorySource.includes(token)) {
    fail(`PDF preview is missing ${token}. Chinese and non-embedded fonts will not render.`)
  }
}
for (const dir of ['cmaps', 'standard_fonts', 'wasm', 'iccs']) {
  if (!pluginSource.includes(`'${dir}'`) || !factorySource.includes(`${dir}/`)) {
    fail(`pdf.js asset directory ${dir} is not served`)
  }
}

console.log(`pdf.worker.min.mjs matches pdfjs-dist@${pinnedVersion}`)
