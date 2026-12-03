import { existsSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { ResolvedConfig } from 'vite'
import { describe, expect, it } from 'vitest'

import { pdfjsFactoryUrls } from '../src/utils/pdfjsFactoryUrls'
import { pdfjsStaticAssetsPlugin, resolvePdfjsAssetPath } from '../vite/pdfjsStaticAssetsPlugin'

describe('pdfjsFactoryUrls', () => {
  it('points getDocument at the packaged CMap, font, wasm, and ICC trees', () => {
    expect(pdfjsFactoryUrls('/')).toEqual({
      cMapUrl: '/pdfjs/cmaps/',
      cMapPacked: true,
      standardFontDataUrl: '/pdfjs/standard_fonts/',
      wasmUrl: '/pdfjs/wasm/',
      iccUrl: '/pdfjs/iccs/',
    })
    expect(pdfjsFactoryUrls('/app')).toEqual({
      cMapUrl: '/app/pdfjs/cmaps/',
      cMapPacked: true,
      standardFontDataUrl: '/app/pdfjs/standard_fonts/',
      wasmUrl: '/app/pdfjs/wasm/',
      iccUrl: '/app/pdfjs/iccs/',
    })
  })
})

describe('resolvePdfjsAssetPath', () => {
  const packageRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../node_modules/pdfjs-dist')

  it('maps a CMap URL onto the pdfjs-dist file and rejects traversal', () => {
    const file = resolvePdfjsAssetPath(packageRoot, '/pdfjs/cmaps/GB-EUC-H.bcmap')
    expect(file.kind).toBe('file')
    if (file.kind === 'file') {
      expect(file.filePath.endsWith('/cmaps/GB-EUC-H.bcmap')).toBe(true)
    }
    expect(resolvePdfjsAssetPath(packageRoot, '/pdfjs/cmaps/../../package.json').kind).toBe('deny')
    expect(resolvePdfjsAssetPath(packageRoot, '/pdf.worker.min.mjs').kind).toBe('ignore')
  })
})

describe('pdfjs static asset build copy', () => {
  const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')

  it('writes CMaps, fonts, wasm, and ICC profiles into dist/pdfjs on build', () => {
    const dest = mkdtempSync(join(tmpdir(), 'pdfjs-assets-'))
    const plugin = pdfjsStaticAssetsPlugin()
    try {
      plugin.configResolved?.call(plugin, {
        root: frontendRoot,
        command: 'build',
        build: { outDir: dest },
      } as ResolvedConfig)
      const closeBundle = plugin.closeBundle
      if (typeof closeBundle !== 'function') {
        throw new Error('closeBundle hook missing')
      }
      closeBundle.call(plugin)
      expect(existsSync(join(dest, 'pdfjs/cmaps/GB-EUC-H.bcmap'))).toBe(true)
      expect(existsSync(join(dest, 'pdfjs/standard_fonts/FoxitSerif.pfb'))).toBe(true)
      expect(existsSync(join(dest, 'pdfjs/wasm/openjpeg.wasm'))).toBe(true)
      expect(existsSync(join(dest, 'pdfjs/iccs/CGATS001Compat-v2-micro.icc'))).toBe(true)
    } finally {
      rmSync(dest, { recursive: true, force: true })
    }
  })

  it('does not copy assets during dev', () => {
    const dest = join(tmpdir(), `pdfjs-assets-dev-${process.pid}`)
    rmSync(dest, { recursive: true, force: true })
    const plugin = pdfjsStaticAssetsPlugin()
    plugin.configResolved?.call(plugin, {
      root: frontendRoot,
      command: 'serve',
      build: { outDir: dest },
    } as ResolvedConfig)
    const closeBundle = plugin.closeBundle
    if (typeof closeBundle === 'function') {
      closeBundle.call(plugin)
    }
    expect(existsSync(dest)).toBe(false)
  })
})
