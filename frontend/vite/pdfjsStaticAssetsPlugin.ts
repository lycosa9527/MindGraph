/**
 * Serve pdfjs-dist CMaps, standard fonts, WASM decoders, and ICC profiles
 * from node_modules. Dev reads them directly. Production copies them into
 * dist/pdfjs/ so the SPA catch-all can serve them. They stay out of public/
 * so a pdfjs upgrade cannot leave a stale Adobe tree in git.
 */
import { cpSync, createReadStream, existsSync, statSync } from 'node:fs'
import type { ServerResponse } from 'node:http'
import { extname, join, resolve, sep } from 'node:path'
import type { Plugin, ResolvedConfig } from 'vite'

const ASSET_DIRS = ['cmaps', 'standard_fonts', 'wasm', 'iccs'] as const

const MIME_BY_EXT: Record<string, string> = {
  '.bcmap': 'application/octet-stream',
  '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf',
  '.otf': 'font/otf',
  '.icc': 'application/vnd.iccprofile',
  '.wasm': 'application/wasm',
  '.js': 'text/javascript',
  '.mjs': 'text/javascript',
}

const FILE_NAME = /^[A-Za-z0-9._-]+$/

export type PdfjsAssetLookup =
  { kind: 'ignore' } | { kind: 'deny' } | { kind: 'file'; filePath: string }

export function resolvePdfjsAssetPath(packageRoot: string, rawUrl: string): PdfjsAssetLookup {
  const path = (rawUrl.split('?')[0] || '').replace(/\/+$/, '')
  if (path !== '/pdfjs' && !path.startsWith('/pdfjs/')) return { kind: 'ignore' }
  let rel = path.slice('/pdfjs/'.length)
  try {
    rel = decodeURIComponent(rel)
  } catch {
    return { kind: 'deny' }
  }
  if (!rel || rel.includes('\0') || rel.split('/').includes('..')) return { kind: 'deny' }
  const [dir, fileName, extra] = rel.split('/')
  if (!dir || !fileName || extra !== undefined) return { kind: 'deny' }
  if (!ASSET_DIRS.includes(dir as (typeof ASSET_DIRS)[number])) return { kind: 'deny' }
  if (!FILE_NAME.test(fileName)) return { kind: 'deny' }
  const allowedRoot = resolve(packageRoot, dir) + sep
  const full = resolve(packageRoot, dir, fileName)
  if (!full.startsWith(allowedRoot)) return { kind: 'deny' }
  return { kind: 'file', filePath: full }
}

function mimeFor(filePath: string): string {
  return MIME_BY_EXT[extname(filePath).toLowerCase()] || 'application/octet-stream'
}

export function copyPdfjsStaticAssets(packageRoot: string, destinationRoot: string): void {
  for (const dir of ASSET_DIRS) {
    const source = join(packageRoot, dir)
    if (!existsSync(source)) {
      throw new Error(`pdfjs-dist is missing ${dir}. Run npm ci in frontend/.`)
    }
    cpSync(source, join(destinationRoot, dir), { recursive: true })
  }
}

function sendFile(res: ServerResponse, filePath: string): void {
  res.statusCode = 200
  res.setHeader('Content-Type', mimeFor(filePath))
  createReadStream(filePath).pipe(res)
}

export function pdfjsStaticAssetsPlugin(): Plugin {
  let viteRoot = ''
  let outDir = ''
  let isBuild = false

  return {
    name: 'mindgraph-pdfjs-static-assets',
    configResolved(config: ResolvedConfig) {
      viteRoot = config.root
      outDir = resolve(config.root, config.build.outDir)
      isBuild = config.command === 'build'
    },
    configureServer(server) {
      const packageRoot = join(server.config.root, 'node_modules', 'pdfjs-dist')
      server.middlewares.use((req, res, next) => {
        const lookup = resolvePdfjsAssetPath(packageRoot, req.url || '')
        if (lookup.kind === 'ignore') {
          next()
          return
        }
        const missing =
          lookup.kind !== 'file' ||
          !existsSync(lookup.filePath) ||
          !statSync(lookup.filePath).isFile()
        if (missing) {
          res.statusCode = 404
          res.end()
          return
        }
        sendFile(res, lookup.filePath)
      })
    },
    closeBundle() {
      if (!isBuild) return
      copyPdfjsStaticAssets(join(viteRoot, 'node_modules', 'pdfjs-dist'), join(outDir, 'pdfjs'))
    },
  }
}
