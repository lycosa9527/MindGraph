/**
 * Prefill the canvas node-image prompt from diagram type, topic, branches, and node.
 */
import type { UseLanguageTranslate } from '@/composables/core/useLanguage'
import { getDiagramTypeDisplayName } from '@/composables/editor/useDiagramLabels'
import type { LocaleCode } from '@/i18n/locales'
import type { Connection, DiagramNode } from '@/types'
import { collectMindMapExplainContext } from '@/utils/mindMapExplainContext'

function joinBranches(branches: string[], locale: LocaleCode): string {
  const sep = locale === 'zh' || locale === 'zh-tw' ? '、' : ', '
  return branches.join(sep)
}

export function buildNodeGenerateImagePrompt(options: {
  nodes: DiagramNode[]
  connections: Connection[]
  nodeId: string
  diagramType: string | null | undefined
  locale: LocaleCode
  t: UseLanguageTranslate
}): string | null {
  const ctx = collectMindMapExplainContext(
    options.nodes,
    options.connections,
    options.nodeId,
    options.diagramType
  )
  if (!ctx) return null

  const diagramKey = ctx.diagramType === 'mind_map' ? 'mindmap' : ctx.diagramType
  const diagram = getDiagramTypeDisplayName(diagramKey, options.locale)
  const topic = ctx.topic || ctx.selectedNode
  const branches = ctx.topLevelBranches.filter((label) => label !== ctx.selectedNode)
  const named = {
    diagram,
    topic,
    branches: joinBranches(branches, options.locale),
    node: ctx.selectedNode,
  }
  if (branches.length === 0) {
    return options.t('canvas.nodeGenerateImage.promptNoBranches', named)
  }
  return options.t('canvas.nodeGenerateImage.promptTemplate', named)
}
