import type { Connection, DiagramNode } from '@/types'
import { isMindMapTreeConnection } from '@/utils/mindMapLocation'
import { type MindMapOutlineNode, buildMindMapOutlineTree } from '@/utils/mindMapOutlineTree'
import { type DiagramBriefTranslate, buildMindmateDiagramBrief } from '@/utils/mindmateDiagramBrief'

export interface Palette {
  primary: string
  accent: string
  text: string
  background: string
}

export interface Slide {
  layout: 'cards' | 'steps' | 'compare' | 'question' | 'spotlight'
  title: string
  items: string[]
  notes: string
}

export interface Deck {
  title: string
  subtitle: string
  slides: Slide[]
  palette?: Palette
}

export interface PageSource {
  title: string
  type: string
  spec: Record<string, unknown>
  outline: string
  draft: Deck
}

/** Local slide previews and legacy handouts only, never sent to the page builder. */
export const themes = {
  orbit: {
    palette: { primary: '#7597ff', accent: '#67edd3', background: '#091535', text: '#f4f7ff' },
  },
  paper: {
    palette: { primary: '#b54630', accent: '#ef9968', background: '#faf3e6', text: '#32271f' },
  },
  grid: {
    palette: { primary: '#2655bd', accent: '#71d4ec', background: '#f1f6ff', text: '#102853' },
  },
}

export type Theme = keyof typeof themes

export interface PlayerData {
  deck: Deck
  palette: Palette
  theme: Theme
  labels: {
    previous: string
    next: string
    reveal: string
    notes: string
    diagram: string
    back: string
    overview: string
    fullscreen: string
  }
}

function branchText(node: MindMapOutlineNode): string {
  const children = node.children.map(branchText).filter(Boolean)
  return [node.text, children.join(' · ')].filter(Boolean).join(' — ')
}

/** A playable first draft, even before sending a prompt or choosing a skill. */
export function pageSource(
  title: string,
  type: string,
  spec: Record<string, unknown>,
  nodes: DiagramNode[],
  connections: Connection[],
  t: DiagramBriefTranslate
): PageSource {
  const outline = buildMindmateDiagramBrief(
    type,
    nodes,
    connections,
    t,
    String(spec.focus_question ?? '')
  )
  const isMap = type === 'mindmap' || type === 'mind_map'
  const root = isMap
    ? buildMindMapOutlineTree(nodes, connections.filter(isMindMapTreeConnection))[0]
    : null
  const topic = root?.text || nodes.find((n) => n.type === 'topic')?.text?.trim() || title.trim()
  const heading =
    title.trim() ||
    topic ||
    nodes.find((node) => node.text?.trim())?.text.trim() ||
    t('sidebar.resource.courseResource')
  const slides: Slide[] = []
  function group(label: string, texts: string[]) {
    const items = texts.map((item) => item.trim()).filter(Boolean)
    for (let i = 0; i < items.length && slides.length < 16; i += 6) {
      const part = items.slice(i, i + 6)
      slides.push({
        title: label,
        layout:
          type === 'flow_map'
            ? 'steps'
            : part.length === 1
              ? 'spotlight'
              : part.length === 2
                ? 'compare'
                : 'cards',
        items: part,
        notes: '',
      })
    }
  }
  if (root?.children.some((branch) => branch.children.length)) {
    for (const branch of root.children) {
      if (branch.children.length) group(branch.text, branch.children.map(branchText))
      else group(topic, [branch.text])
    }
  } else {
    const texts = nodes.map((node) => node.text?.trim()).filter((text) => text && text !== topic)
    group(topic || heading, texts)
  }
  if (!slides.length) group(heading, [topic || heading])
  return {
    title: heading,
    type,
    spec: JSON.parse(JSON.stringify(spec)),
    outline: (outline || nodes.map((node) => node.text).join('\n')).slice(0, 20000),
    draft: { title: heading, subtitle: topic === heading ? '' : topic, slides },
  }
}
