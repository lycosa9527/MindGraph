/**
 * Context-aware conversational edit suggestions & guide items for Novak concept maps.
 *
 * Dynamically picks live concept & linking-phrase labels from the active canvas so
 * users immediately see natural one-click examples for adding/deleting nodes, links,
 * linking phrases, and expanding 3 interrelated concepts around any target node.
 */
import type { DiagramNode } from '@/types'

export interface ConceptMapGuideRow {
  id: string
  label: string
  pills: Array<{
    id: string
    label: string
    phrase: string
  }>
}

function pickCanvasLabels(nodes: readonly DiagramNode[] | undefined): {
  primaryConcept: string
  secondaryConcept: string
  linkingPhrase: string
} {
  const concepts: string[] = []
  const phrases: string[] = []
  for (const node of nodes ?? []) {
    const text = (node.text ?? '').trim()
    if (!text) continue
    if (node.type === 'linking_phrase' || node.data?.novakRole === 'linking_phrase') {
      phrases.push(text)
      continue
    }
    if (
      node.id === 'focus-question' ||
      node.id === 'topic' ||
      node.type === 'topic' ||
      node.type === 'center' ||
      node.type === 'boundary' ||
      node.data?.novakRole === 'focus_question'
    ) {
      continue
    }
    concepts.push(text)
  }

  const primaryConcept = concepts[1] ?? concepts[0] ?? '太阳光照量'
  const secondaryConcept = concepts[2] ?? concepts[0] ?? '季节性温度变化'
  const linkingPhrase = phrases[0] ?? '决定于'
  return { primaryConcept, secondaryConcept, linkingPhrase }
}

/** Welcome message shown in the one-sentence panel when editing a Novak concept map. */
export function conceptMapOneSentenceWelcome(isZh: boolean): string {
  if (isZh) {
    return (
      '已进入概念图对话式修改。你可以让我：\n' +
      '• 增删节点、连线或连接词（例如“把「A」连到「B」，连接词为「驱动」”）\n' +
      '• 在某个节点附近拓展内容（由该节点向外生成 3 个相互关联且紧扣主题的新概念）'
    )
  }
  return (
    'Concept map conversational edit is ready. You can ask me to:\n' +
    '• Add, delete, or rename concepts, links, and linking phrases\n' +
    '• Expand around any node (generates 3 interrelated, on-theme concepts outward)'
  )
}

/** Rotating suggestion phrases tailored to the current concept map canvas. */
export function buildConceptMapOneSentenceSuggestions(
  nodes: readonly DiagramNode[] | undefined,
  isZh: boolean
): string[] {
  const { primaryConcept, secondaryConcept, linkingPhrase } = pickCanvasLabels(nodes)
  if (isZh) {
    return [
      `在「${primaryConcept}」附近拓展部分内容`,
      `在「${primaryConcept}」下添加新概念并补充连接词`,
      `在「${primaryConcept}」和「${secondaryConcept}」之间添加连线与连接词`,
      `删除「${secondaryConcept}」节点`,
      `删除连接词「${linkingPhrase}」`,
      `把连接词「${linkingPhrase}」改成更精准的动词`,
    ]
  }
  return [
    `Expand 3 related concepts around "${primaryConcept}"`,
    `Add a new concept linked from "${primaryConcept}"`,
    `Connect "${primaryConcept}" to "${secondaryConcept}" with a linking phrase`,
    `Delete the concept "${secondaryConcept}"`,
    `Delete the linking phrase "${linkingPhrase}"`,
  ]
}

/** Action-guide rows shown when the user clicks the Kitty icon inside 「对话式修改」. */
export function buildConceptMapOneSentenceGuideRows(
  nodes: readonly DiagramNode[] | undefined,
  isZh: boolean
): ConceptMapGuideRow[] {
  const { primaryConcept, secondaryConcept, linkingPhrase } = pickCanvasLabels(nodes)
  if (isZh) {
    return [
      {
        id: 'expand_around_node',
        label: '节点附近拓展（3个关联概念）',
        pills: [
          {
            id: 'by_name',
            label: '按名称',
            phrase: `在「${primaryConcept}」附近拓展部分内容`,
          },
          {
            id: 'selected',
            label: '选中节点',
            phrase: '在这个节点附近拓展部分内容',
          },
        ],
      },
      {
        id: 'add_concept',
        label: '增加概念节点',
        pills: [
          {
            id: 'add_child',
            label: '新增并连接',
            phrase: `在「${primaryConcept}」下添加一个相关概念并写上连接词`,
          },
        ],
      },
      {
        id: 'delete_node',
        label: '删除概念节点',
        pills: [
          {
            id: 'by_name',
            label: '按名称',
            phrase: `删除「${secondaryConcept}」节点`,
          },
          {
            id: 'selected',
            label: '选中节点',
            phrase: '删除这个节点',
          },
        ],
      },
      {
        id: 'add_link',
        label: '增加连线与连接词',
        pills: [
          {
            id: 'connect_two',
            label: '连接两节点',
            phrase: `在「${primaryConcept}」和「${secondaryConcept}」之间添加连线，连接词为「影响」`,
          },
        ],
      },
      {
        id: 'delete_link',
        label: '删除连线 / 连接词',
        pills: [
          {
            id: 'del_edge',
            label: '删连线',
            phrase: `删除「${primaryConcept}」和「${secondaryConcept}」之间的连线`,
          },
          {
            id: 'del_phrase',
            label: '删连接词',
            phrase: `删除连接词「${linkingPhrase}」`,
          },
        ],
      },
      {
        id: 'update_phrase',
        label: '修改节点 / 连接词',
        pills: [
          {
            id: 'rename_phrase',
            label: '改连接词',
            phrase: `把连接词「${linkingPhrase}」改成「取决于」`,
          },
        ],
      },
    ]
  }

  return [
    {
      id: 'expand_around_node',
      label: 'Expand around node (3 linked)',
      pills: [
        {
          id: 'by_name',
          label: 'By name',
          phrase: `Expand 3 related concepts around "${primaryConcept}"`,
        },
        {
          id: 'selected',
          label: 'Selected',
          phrase: 'Expand 3 related concepts around this node',
        },
      ],
    },
    {
      id: 'add_concept',
      label: 'Add concept node',
      pills: [
        {
          id: 'add_child',
          label: 'Add & link',
          phrase: `Add a new concept linked from "${primaryConcept}"`,
        },
      ],
    },
    {
      id: 'delete_node',
      label: 'Delete concept node',
      pills: [
        {
          id: 'by_name',
          label: 'By name',
          phrase: `Delete the concept "${secondaryConcept}"`,
        },
        {
          id: 'selected',
          label: 'Selected',
          phrase: 'Delete this node',
        },
      ],
    },
    {
      id: 'add_link',
      label: 'Add link & phrase',
      pills: [
        {
          id: 'connect_two',
          label: 'Link two',
          phrase: `Connect "${primaryConcept}" to "${secondaryConcept}" with linking phrase "influences"`,
        },
      ],
    },
    {
      id: 'delete_link',
      label: 'Delete link / phrase',
      pills: [
        {
          id: 'del_edge',
          label: 'Delete link',
          phrase: `Remove the link between "${primaryConcept}" and "${secondaryConcept}"`,
        },
        {
          id: 'del_phrase',
          label: 'Delete phrase',
          phrase: `Delete linking phrase "${linkingPhrase}"`,
        },
      ],
    },
    {
      id: 'update_phrase',
      label: 'Rename node / phrase',
      pills: [
        {
          id: 'rename_phrase',
          label: 'Edit phrase',
          phrase: `Change linking phrase "${linkingPhrase}" to "depends on"`,
        },
      ],
    },
  ]
}
