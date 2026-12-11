/**
 * Sync zh-tw namespace files from zh with OpenCC cn→tw.
 * Run from frontend/: node scripts/build-zhtw-from-zh.ts [--check] [--all] [--keys=a,b]
 *
 * zh-tw keeps hand-reviewed Taiwan wording (載入, 儲存, 文字方塊, 投影片…), so an
 * existing value is only replaced when it is out of date:
 *   - the key is missing from zh-tw,
 *   - the value is still the Simplified zh text or an English fill,
 *   - the zh value differs from git HEAD (edited in this working tree),
 *   - the key is named in --keys, or --all is passed.
 * Keys no longer in zh are dropped. Key order and export shape follow zh.
 * --check writes nothing and exits 1 when a sync would change any file.
 */
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import * as OpenCC from 'opencc-js'
import * as prettier from 'prettier'

import { I18N_NS_FILES, I18N_ZHTW_MARKER, localeNamespaceBanner } from './i18nFileBanner.ts'

type Messages = Record<string, string>

const __dirname = dirname(fileURLToPath(import.meta.url))
const ROOT = join(__dirname, '../src/locales/messages')
const ZH = join(ROOT, 'zh')
const ZH_TW = join(ROOT, 'zh-tw')
const INDEX_BANNER = `/**\n * zh-tw UI messages — merged namespace bundles.\n * ${I18N_ZHTW_MARKER}\n */\n`
const HAN = /[\u4e00-\u9fff]/

function argValue(name: string): string | null {
  const hit = process.argv.find((arg) => arg.startsWith(`--${name}=`))
  return hit ? hit.slice(name.length + 3) : null
}

function stripLeadingBanner(text: string): string {
  if (!text.startsWith('/**')) {
    return text
  }
  const end = text.indexOf('*/')
  return end < 0 ? text : text.slice(end + 2).replace(/^\n/, '')
}

function messagesOf(mod: Record<string, unknown>): Messages {
  const value = mod.default ?? Object.values(mod)[0]
  return (value ?? {}) as Messages
}

async function importMessages(path: string): Promise<Messages> {
  if (!existsSync(path)) {
    return {}
  }
  return messagesOf(await import(`${pathToFileURL(path).href}?t=${Date.now()}`))
}

function gitRoot(): string | null {
  try {
    return execFileSync('git', ['rev-parse', '--show-toplevel'], {
      cwd: __dirname,
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore'],
    }).trim()
  } catch {
    return null
  }
}

async function zhAtHead(name: string, scratch: string): Promise<Messages | null> {
  const repo = gitRoot()
  if (!repo) {
    return null
  }
  const repoPath = relative(repo, join(ZH, name)).split('\\').join('/')
  let source: string
  try {
    source = execFileSync('git', ['show', `HEAD:${repoPath}`], {
      cwd: repo,
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore'],
      maxBuffer: 1 << 26,
    })
  } catch {
    return {}
  }
  const path = join(scratch, name)
  writeFileSync(path, source, 'utf8')
  return importMessages(path)
}

function isStale(current: string | undefined, zhValue: string, convert: (s: string) => string): boolean {
  if (current === undefined) {
    return true
  }
  if (!HAN.test(zhValue)) {
    return current !== zhValue
  }
  if (!HAN.test(current)) {
    return true
  }
  return current === zhValue && convert(zhValue) !== zhValue
}

function quote(value: string): string {
  const escaped = value
    .replace(/\\/g, '\\\\')
    .replace(/'/g, "\\'")
    .replace(/\r/g, '\\r')
    .replace(/\n/g, '\\n')
    .replace(/\t/g, '\\t')
  return `'${escaped}'`
}

function moduleShape(zhSource: string): { open: string; close: string } {
  const body = stripLeadingBanner(zhSource)
  const open = body.match(/^export [^\n]*\{\s*$/m)?.[0] ?? 'export default {'
  const close = /\}\s*as const\s*$/.test(body.trimEnd()) ? '} as const' : '}'
  return { open, close }
}

async function formatted(text: string, filepath: string): Promise<string> {
  const config = (await prettier.resolveConfig(filepath)) ?? {}
  return prettier.format(text, { ...config, filepath })
}

async function buildNamespace(
  ns: string,
  convert: (s: string) => string,
  scratch: string,
  options: { all: boolean; keys: Set<string> }
): Promise<{ text: string; refreshed: number }> {
  const name = `${ns}.ts`
  const zhPath = join(ZH, name)
  const zh = await importMessages(zhPath)
  const tw = await importMessages(join(ZH_TW, name))
  const head = options.all ? null : await zhAtHead(name, scratch)

  let refreshed = 0
  const lines: string[] = []
  for (const [key, zhValue] of Object.entries(zh)) {
    const editedSinceHead = head !== null && head[key] !== zhValue
    const refresh =
      options.all || options.keys.has(key) || editedSinceHead || isStale(tw[key], zhValue, convert)
    const value = refresh ? convert(zhValue) : tw[key]
    if (refresh && value !== tw[key]) {
      refreshed += 1
    }
    lines.push(`  ${quote(key)}: ${quote(value)},`)
  }
  const { open, close } = moduleShape(readFileSync(zhPath, 'utf8'))
  const source = `${localeNamespaceBanner('zh-tw', ns)}\n${open}\n${lines.join('\n')}\n${close}\n`
  return { text: await formatted(source, join(ZH_TW, name)), refreshed }
}

async function buildIndex(): Promise<string> {
  const body = stripLeadingBanner(readFileSync(join(ZH, 'index.ts'), 'utf8'))
  return formatted(`${INDEX_BANNER}\n${body}`, join(ZH_TW, 'index.ts'))
}

async function main(): Promise<void> {
  const checkOnly = process.argv.includes('--check')
  const all = process.argv.includes('--all')
  const keys = new Set((argValue('keys') ?? '').split(',').map((key) => key.trim()).filter(Boolean))
  const convert = OpenCC.Converter({ from: 'cn', to: 'tw' })
  if (!existsSync(ZH_TW)) {
    mkdirSync(ZH_TW, { recursive: true })
  }

  const scratch = mkdtempSync(join(tmpdir(), 'zhtw-head-'))
  const stale: string[] = []
  try {
    const outputs: Array<{ name: string; text: string; refreshed: number }> = []
    for (const ns of I18N_NS_FILES) {
      const built = await buildNamespace(ns, convert, scratch, { all, keys })
      outputs.push({ name: `${ns}.ts`, ...built })
    }
    outputs.push({ name: 'index.ts', text: await buildIndex(), refreshed: 0 })

    for (const { name, text, refreshed } of outputs) {
      const dstPath = join(ZH_TW, name)
      const current = existsSync(dstPath) ? readFileSync(dstPath, 'utf8') : ''
      if (text === current) {
        continue
      }
      stale.push(name)
      if (!checkOnly) {
        writeFileSync(dstPath, text, 'utf8')
        console.log(`wrote ${name} (${refreshed} value(s) converted)`)
      }
    }
  } finally {
    rmSync(scratch, { recursive: true, force: true })
  }

  if (checkOnly && stale.length > 0) {
    console.error(`zh-tw is out of date with zh (${stale.join(', ')}). Run: npm run i18n:build-zhtw`)
    process.exit(1)
  }
  console.log(stale.length > 0 ? `zh-tw updated: ${stale.length} file(s)` : 'zh-tw matches zh')
}

main().catch((error: unknown) => {
  console.error(error)
  process.exit(1)
})
