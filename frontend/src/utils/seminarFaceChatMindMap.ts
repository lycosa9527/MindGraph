/**
 * A teaching-research mind map from face-to-face minutes, saved as a .mg file.
 */
import { encodeMgFileContents } from '@/utils/mgInterchange'
import type { FaceChatMinutesModel, FaceChatMinutesSection } from '@/utils/seminarFaceChatReview'

export interface FaceChatMindMapBranch {
  text: string
  children?: FaceChatMindMapBranch[]
}

const FILE_NAME = /[\\/:*?"<>|]/g

function leaf(text: string): FaceChatMindMapBranch | null {
  const label = text.replace(/\s+/g, ' ').trim()
  if (!label) return null
  return { text: label.slice(0, 240) }
}

function branch(title: string, lines: string[]): FaceChatMindMapBranch | null {
  const children = lines.map(leaf).filter((item): item is FaceChatMindMapBranch => item !== null)
  const text = title.replace(/\s+/g, ' ').trim()
  if (!text || !children.length) return null
  return { text: text.slice(0, 40), children: children.slice(0, 8) }
}

export function mindMapSpecFromBranches(
  topic: string,
  branches: Array<FaceChatMindMapBranch | null>
): Record<string, unknown> | null {
  const children = branches.filter((item): item is FaceChatMindMapBranch => item !== null)
  const title = topic.replace(/\s+/g, ' ').trim().slice(0, 80)
  if (!title || !children.length) return null
  return { type: 'mindmap', topic: title, children }
}

export function mindMapSpecFromFaceMinutes(
  model: FaceChatMinutesModel,
  titleFor: (section: FaceChatMinutesSection) => string
): Record<string, unknown> | null {
  const branches = model.sections.map((section) => {
    const lines = [...section.bullets]
    for (const block of section.blocks ?? []) {
      if (block.title) lines.push(block.title)
      lines.push(...block.bullets)
    }
    for (const step of section.steps ?? []) {
      const text = [step.when, step.who, step.text].filter(Boolean).join(' ')
      if (text) lines.push(text)
    }
    for (const todo of section.todos ?? []) {
      lines.push(todo.owner ? `${todo.owner}：${todo.text}` : todo.text)
    }
    return branch(titleFor(section), lines)
  })
  return mindMapSpecFromBranches(model.title || model.summary, branches)
}

export function mindMapSpecFromSeminarCard(input: {
  topic: string
  goals: Array<{ goal: string; status: string }>
  consensus: string[]
  open: string[]
  tasks: string[]
  quotes: string[]
  labels: {
    goals: string
    consensus: string
    open: string
    tasks: string
    quotes: string
    met: string
    partial: string
    untouched: string
  }
}): Record<string, unknown> | null {
  const statusText = (status: string): string => {
    if (status === 'met') return input.labels.met
    if (status === 'partial') return input.labels.partial
    return input.labels.untouched
  }
  return mindMapSpecFromBranches(input.topic, [
    branch(
      input.labels.goals,
      input.goals.map((item) => `${item.goal}（${statusText(item.status)}）`)
    ),
    branch(input.labels.consensus, input.consensus),
    branch(input.labels.open, input.open),
    branch(input.labels.quotes, input.quotes),
    branch(input.labels.tasks, input.tasks),
  ])
}

export function faceChatDiagramFilename(topic: string): string {
  const stem = topic.replace(FILE_NAME, ' ').replace(/\s+/g, ' ').trim().slice(0, 40)
  return `${stem || 'face-chat'}.mg`
}

export async function downloadMindMapMg(
  spec: Record<string, unknown>,
  filename: string
): Promise<void> {
  const bytes = await encodeMgFileContents(JSON.stringify(spec))
  const blob = new Blob([new Uint8Array(bytes)], { type: 'application/octet-stream' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename.endsWith('.mg') ? filename : `${filename}.mg`
  link.click()
  URL.revokeObjectURL(url)
}
