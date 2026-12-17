/**
 * Same menu tokens as the signed-in canvas, without downloading webfonts.
 * Each stack already prefers a face Windows or macOS ships.
 */
import type { DiagramData } from '@/types'
import { DIAGRAM_NODE_FONT_STACK } from '@/utils/diagramNodeFontStack'

export const DIAGRAM_CANVAS_FONT_STACKS: Record<string, string> = {
  SimSun: "SimSun, 'Songti SC', 'STSong', serif",
  KaiTi: "KaiTi, 'Kaiti SC', 'STKaiti', 'KaiTi_GB2312', serif",
  Inter: "'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', 'Segoe UI', sans-serif",
  'Space Grotesk': "'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', 'Segoe UI', sans-serif",
  'Microsoft YaHei': "'Microsoft YaHei', 'PingFang SC', 'Hiragino Sans GB', sans-serif",
  Arial: "Arial, 'PingFang SC', 'Microsoft YaHei', sans-serif",
}

export function diagramPaintFontFamily(
  stored: string | null | undefined,
  fallback: string = DIAGRAM_NODE_FONT_STACK
): string {
  const token = stored?.trim()
  if (!token) return fallback
  return DIAGRAM_CANVAS_FONT_STACKS[token] ?? token
}

export function ensureDiagramCanvasFonts(_tokens: Iterable<string>): Promise<void> {
  return Promise.resolve()
}

export function diagramFontTokensInUse(_data: DiagramData | null | undefined): string[] {
  return []
}
