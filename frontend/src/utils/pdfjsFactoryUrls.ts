/**
 * pdf.js 6 loads CMaps, standard fonts, WASM decoders, and ICC profiles by URL.
 * Chinese PDFs that use a predefined CMap (GB-EUC-H, UniGB-UCS2-H, …) paint
 * .notdef dots when these URLs are missing, even when the font is embedded.
 */

export type PdfjsFactoryUrls = {
  cMapUrl: string
  cMapPacked: true
  standardFontDataUrl: string
  wasmUrl: string
  iccUrl: string
}

export function pdfjsFactoryUrls(baseUrl: string): PdfjsFactoryUrls {
  const root = `${baseUrl.replace(/\/?$/, '/')}pdfjs/`
  return {
    cMapUrl: `${root}cmaps/`,
    cMapPacked: true,
    standardFontDataUrl: `${root}standard_fonts/`,
    wasmUrl: `${root}wasm/`,
    iccUrl: `${root}iccs/`,
  }
}
