/**
 * Default Novak bipartite concept map template ("Why Do We Have Seasons?").
 * Loaded immediately when opening a new concept map canvas so users see a
 * publication-grade editable Novak hierarchy right away, with unified solid lines.
 */
import { DEFAULT_MIND_MAP_THEME_ID } from '@/config/mindMapThemes'
import {
  NOVAK_CONCEPT_NODE_STYLE,
  NOVAK_EDGE_STYLE,
  NOVAK_EXAMPLE_NODE_STYLE,
  NOVAK_FOCUS_BANNER_STYLE,
  NOVAK_ROOT_NODE_STYLE,
} from '@/config/novakConceptMapStyle'
import type { LocaleCode } from '@/i18n/locales'
import type { Connection, DiagramNode } from '@/types'

function isChineseLocale(lang: LocaleCode): boolean {
  return lang === 'zh' || lang === 'zh-tw' || lang.startsWith('zh-')
}

function makeBipartiteEdge(
  id: string,
  source: string,
  target: string,
  direction: 'none' | 'target',
  options?: {
    sourceHandle?: string
    targetHandle?: string
    curveOffset?: { x: number; y: number }
  }
): Connection {
  return {
    id,
    source,
    target,
    sourceHandle: options?.sourceHandle ?? 'source-bottom',
    targetHandle: options?.targetHandle ?? 'target-top',
    handlesLocked: false,
    arrowheadDirection: direction,
    arrowheadLocked: true,
    ...(options?.curveOffset ? { curveOffset: options.curveOffset } : {}),
    style: { ...NOVAK_EDGE_STYLE },
  }
}

export function buildNovakConceptMapDefaultTemplate(lang: LocaleCode): Record<string, unknown> {
  const zh = isChineseLocale(lang)
  const focusQuestion = zh ? '为什么地球上会有四季变化？' : 'Why do we have seasons?'
  const focusBannerText = zh ? `焦点问题：${focusQuestion}` : `Focus question: ${focusQuestion}`

  const nodes: DiagramNode[] = [
    {
      id: 'focus-question',
      type: 'topic',
      text: focusBannerText,
      position: { x: 315, y: 10 },
      style: { ...NOVAK_FOCUS_BANNER_STYLE },
      data: { novakRole: 'focus_question' },
    },
    {
      id: 'c1',
      type: 'branch',
      text: zh ? '四季' : 'Seasons',
      position: { x: 430, y: 86 },
      style: { ...NOVAK_ROOT_NODE_STYLE },
      data: { novakRole: 'root', level: 0, branchGroup: 'root' },
    },
    {
      id: 'lp1',
      type: 'linking_phrase',
      text: zh ? '决定于' : 'are determined by',
      position: { x: 440, y: 158 },
      data: { novakRole: 'linking_phrase', propositionType: 'dynamic', isCrossLink: false },
    },
    {
      id: 'c2',
      type: 'branch',
      text: zh ? '太阳光照量' : 'Amount of Sunlight',
      position: { x: 414, y: 214 },
      style: { ...NOVAK_CONCEPT_NODE_STYLE },
      data: { novakRole: 'concept', level: 1, branchGroup: 'core_driver' },
    },
    {
      id: 'lp2',
      type: 'linking_phrase',
      text: zh ? '导致' : 'results in',
      position: { x: 586, y: 222 },
      data: { novakRole: 'linking_phrase', propositionType: 'dynamic', isCrossLink: false },
    },
    {
      id: 'c3',
      type: 'branch',
      text: zh ? '季节性温度变化' : 'Seasonal Temperature Variations',
      position: { x: 694, y: 214 },
      style: { ...NOVAK_CONCEPT_NODE_STYLE },
      data: { novakRole: 'concept', level: 1, branchGroup: 'effect' },
    },
    {
      id: 'lp3',
      type: 'linking_phrase',
      text: zh ? '决定于' : 'is determined by',
      position: { x: 440, y: 290 },
      data: { novakRole: 'linking_phrase', propositionType: 'dynamic', isCrossLink: false },
    },
    {
      id: 'c4',
      type: 'branch',
      text: zh ? '白昼长度' : 'Length of Day',
      position: { x: 240, y: 350 },
      style: { ...NOVAK_CONCEPT_NODE_STYLE },
      data: { novakRole: 'concept', level: 2, branchGroup: 'day_length' },
    },
    {
      id: 'c5',
      type: 'branch',
      text: zh ? '太阳地平高度' : 'Height of Sun above Horizon',
      position: { x: 586, y: 350 },
      style: { ...NOVAK_CONCEPT_NODE_STYLE },
      data: { novakRole: 'concept', level: 2, branchGroup: 'sun_height' },
    },
    {
      id: 'lp4',
      type: 'linking_phrase',
      text: zh ? '更长于' : 'is longer in',
      position: { x: 118, y: 428 },
      data: { novakRole: 'linking_phrase', propositionType: 'static', isCrossLink: false },
    },
    {
      id: 'lp8',
      type: 'linking_phrase',
      text: zh ? '共同决定于' : 'are determined by',
      position: { x: 428, y: 428 },
      data: { novakRole: 'linking_phrase', propositionType: 'dynamic', isCrossLink: true },
    },
    {
      id: 'lp7',
      type: 'linking_phrase',
      text: zh ? '更低在' : 'is lower in',
      position: { x: 760, y: 428 },
      data: { novakRole: 'linking_phrase', propositionType: 'static', isCrossLink: false },
    },
    {
      id: 'c6',
      type: 'branch',
      text: zh ? '夏季' : 'Summer',
      position: { x: 86, y: 496 },
      style: { ...NOVAK_EXAMPLE_NODE_STYLE },
      data: { novakRole: 'example', level: 3, branchGroup: 'season_summer' },
    },
    {
      id: 'c8',
      type: 'branch',
      text: zh ? '地轴 23.5° 倾角' : '23.5° Tilt of Axis',
      position: { x: 256, y: 496 },
      style: { ...NOVAK_CONCEPT_NODE_STYLE },
      data: { novakRole: 'concept', level: 3, branchGroup: 'axial_tilt' },
    },
    {
      id: 'c9',
      type: 'branch',
      text: zh ? '公转轨道位置' : 'Position in Orbit',
      position: { x: 546, y: 496 },
      style: { ...NOVAK_CONCEPT_NODE_STYLE },
      data: { novakRole: 'concept', level: 3, branchGroup: 'orbital_position' },
    },
    {
      id: 'c7',
      type: 'branch',
      text: zh ? '冬季' : 'Winter',
      position: { x: 752, y: 496 },
      style: { ...NOVAK_EXAMPLE_NODE_STYLE },
      data: { novakRole: 'example', level: 3, branchGroup: 'season_winter' },
    },
    {
      id: 'lp14',
      type: 'linking_phrase',
      text: zh ? '对……几乎无影响' : 'has little effect on',
      position: { x: 868, y: 496 },
      data: { novakRole: 'linking_phrase', propositionType: 'dynamic', isCrossLink: true },
    },
    {
      id: 'lp9',
      type: 'linking_phrase',
      text: zh ? '在夏季指向' : 'in summer points toward',
      position: { x: 298, y: 576 },
      data: { novakRole: 'linking_phrase', propositionType: 'dynamic', isCrossLink: false },
    },
    {
      id: 'lp10',
      type: 'linking_phrase',
      text: zh ? '使地轴指向或背离' : 'points axis toward or away from',
      position: { x: 454, y: 576 },
      data: { novakRole: 'linking_phrase', propositionType: 'dynamic', isCrossLink: true },
    },
    {
      id: 'lp11',
      type: 'linking_phrase',
      text: zh ? '伴随' : 'with',
      position: { x: 668, y: 576 },
      data: { novakRole: 'linking_phrase', propositionType: 'static', isCrossLink: false },
    },
    {
      id: 'c10',
      type: 'branch',
      text: zh ? '太阳' : 'Sun',
      position: { x: 396, y: 646 },
      style: { ...NOVAK_CONCEPT_NODE_STYLE },
      data: { novakRole: 'concept', level: 4, branchGroup: 'astronomical_anchor' },
    },
    {
      id: 'c11',
      type: 'branch',
      text: zh ? '日地距离微小变化' : 'Slight Variation in Distance',
      position: { x: 614, y: 646 },
      style: { ...NOVAK_CONCEPT_NODE_STYLE },
      data: { novakRole: 'concept', level: 4, branchGroup: 'orbital_position' },
    },
    {
      id: 'lp13',
      type: 'linking_phrase',
      text: zh ? '仅具有' : 'has',
      position: { x: 662, y: 718 },
      data: { novakRole: 'linking_phrase', propositionType: 'dynamic', isCrossLink: false },
    },
    {
      id: 'c12',
      type: 'branch',
      text: zh ? '可忽略的影响' : 'Negligible Effect',
      position: { x: 628, y: 776 },
      style: { ...NOVAK_CONCEPT_NODE_STYLE },
      data: { novakRole: 'concept', level: 5, branchGroup: 'orbital_position' },
    },
  ]

  const connections: Connection[] = [
    makeBipartiteEdge('e-c1-lp1', 'c1', 'lp1', 'none'),
    makeBipartiteEdge('e-lp1-c2', 'lp1', 'c2', 'target'),
    makeBipartiteEdge('e-c2-lp2', 'c2', 'lp2', 'none', {
      sourceHandle: 'source-right',
      targetHandle: 'target-left',
    }),
    makeBipartiteEdge('e-lp2-c3', 'lp2', 'c3', 'target', {
      sourceHandle: 'source-right',
      targetHandle: 'target-left',
    }),
    makeBipartiteEdge('e-c2-lp3', 'c2', 'lp3', 'none'),
    makeBipartiteEdge('e-lp3-c4', 'lp3', 'c4', 'target'),
    makeBipartiteEdge('e-lp3-c5', 'lp3', 'c5', 'target'),
    makeBipartiteEdge('e-c4-lp4', 'c4', 'lp4', 'none'),
    makeBipartiteEdge('e-lp4-c6', 'lp4', 'c6', 'target'),
    makeBipartiteEdge('e-c5-lp7', 'c5', 'lp7', 'none'),
    makeBipartiteEdge('e-lp7-c7', 'lp7', 'c7', 'target'),
    makeBipartiteEdge('e-c4-lp8', 'c4', 'lp8', 'none'),
    makeBipartiteEdge('e-c5-lp8', 'c5', 'lp8', 'none'),
    makeBipartiteEdge('e-lp8-c8', 'lp8', 'c8', 'target'),
    makeBipartiteEdge('e-lp8-c9', 'lp8', 'c9', 'target'),
    makeBipartiteEdge('e-c8-lp9', 'c8', 'lp9', 'none'),
    makeBipartiteEdge('e-lp9-c10', 'lp9', 'c10', 'target'),
    makeBipartiteEdge('e-c9-lp10', 'c9', 'lp10', 'none'),
    makeBipartiteEdge('e-lp10-c10', 'lp10', 'c10', 'target'),
    makeBipartiteEdge('e-c9-lp11', 'c9', 'lp11', 'none'),
    makeBipartiteEdge('e-lp11-c11', 'lp11', 'c11', 'target'),
    makeBipartiteEdge('e-c11-lp13', 'c11', 'lp13', 'none'),
    makeBipartiteEdge('e-lp13-c12', 'lp13', 'c12', 'target'),
    makeBipartiteEdge('e-c12-lp14', 'c12', 'lp14', 'none', {
      sourceHandle: 'source-right',
      targetHandle: 'target-bottom',
    }),
    makeBipartiteEdge('e-lp14-c3', 'lp14', 'c3', 'target', {
      sourceHandle: 'source-top',
      targetHandle: 'target-right',
    }),
  ]

  return {
    type: 'concept_map',
    _mindmap_theme: DEFAULT_MIND_MAP_THEME_ID,
    topic: focusBannerText,
    focus_question: focusQuestion,
    nodes,
    connections,
  }
}
