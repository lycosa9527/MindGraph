import { describe, expect, it } from 'vitest'

import type { UseLanguageTranslate } from '@/composables/core/useLanguage'
import type { Connection, DiagramNode } from '@/types'
import { buildNodeGenerateImagePrompt } from '@/utils/nodeGenerateImagePrompt'

function node(id: string, text: string, type: DiagramNode['type']): DiagramNode {
  return { id, text, type }
}

function edge(source: string, target: string): Connection {
  return { id: `${source}-${target}`, source, target }
}

const t = ((key: string, named?: Record<string, unknown> | string): string => {
  const values = named && typeof named === 'object' ? named : {}
  if (key === 'canvas.nodeGenerateImage.promptTemplate') {
    return `用户正在绘制一张${values.diagram}，主题是「${values.topic}」，分支包括：${values.branches}。现在用户要为节点「${values.node}」生成一张配图。`
  }
  if (key === 'canvas.nodeGenerateImage.promptNoBranches') {
    return `用户正在绘制一张${values.diagram}，主题是「${values.topic}」。现在用户要为节点「${values.node}」生成一张配图。`
  }
  return key
}) as UseLanguageTranslate

describe('buildNodeGenerateImagePrompt', () => {
  it('prefills diagram type, topic, branches, and the selected node', () => {
    const prompt = buildNodeGenerateImagePrompt({
      nodes: [
        node('topic', '光合作用', 'topic'),
        node('b1', '叶绿体', 'branch'),
        node('b2', '光反应', 'branch'),
      ],
      connections: [edge('topic', 'b1'), edge('topic', 'b2')],
      nodeId: 'b1',
      diagramType: 'mindmap',
      locale: 'zh',
      t,
    })
    expect(prompt).toContain('思维导图')
    expect(prompt).toContain('光合作用')
    expect(prompt).toContain('叶绿体')
    expect(prompt).toContain('光反应')
    expect(prompt).toContain('节点「叶绿体」')
  })

  it('uses the no-branch template when the map has only a topic', () => {
    const prompt = buildNodeGenerateImagePrompt({
      nodes: [node('topic', '光合作用', 'topic')],
      connections: [],
      nodeId: 'topic',
      diagramType: 'mindmap',
      locale: 'zh',
      t,
    })
    expect(prompt).toBe(
      '用户正在绘制一张思维导图，主题是「光合作用」。现在用户要为节点「光合作用」生成一张配图。'
    )
  })
})
