/**
 * Education-stage (学段) options for AI diagram generation preferences.
 * Values are persisted as Chinese labels on the user row.
 */

export const EDUCATION_STAGES = ['小学', '初中', '高中', '大学', '成人', '专家'] as const

export type EducationStage = (typeof EDUCATION_STAGES)[number]

const EDUCATION_STAGE_SET = new Set<string>(EDUCATION_STAGES)

export function isEducationStage(value: string | null | undefined): value is EducationStage {
  return typeof value === 'string' && EDUCATION_STAGE_SET.has(value)
}

const NODE_RULE_ZH =
  '节点：每个节点只写高度概括的短语（名词或名词短语），禁止完整句子和解释。各学段节点字数同一量级。'
const NODE_RULE_EN =
  'Nodes: every node is a highly compressed phrase (a noun or noun phrase). Never a full sentence or an explanation. Keep node length in the same range at every stage.'

const STAGE_INSTRUCTIONS_ZH: Record<EducationStage, string> = {
  小学: [
    '请按小学学段生成图示。',
    NODE_RULE_ZH,
    '用语：只用日常具体词，不用学科术语、抽象概念名和英文缩写。',
  ].join('\n'),
  初中: [
    '请按初中学段生成图示。',
    NODE_RULE_ZH,
    '用语：清晰白话；可用少量学科词，不另加解释。',
  ].join('\n'),
  高中: ['请按高中学段生成图示。', NODE_RULE_ZH, '用语：规范学科术语，不写科普铺垫。'].join('\n'),
  大学: ['请按大学学段生成图示。', NODE_RULE_ZH, '用语：学科术语与理论名称，不解释入门词。'].join(
    '\n'
  ),
  成人: ['请按成人水平生成图示。', NODE_RULE_ZH, '用语：职场常用专业词，少课堂口吻。'].join('\n'),
  专家: ['请按专家水平生成图示。', NODE_RULE_ZH, '用语：领域术语，不写定义和科普。'].join('\n'),
}

const STAGE_INSTRUCTIONS_EN: Record<EducationStage, string> = {
  小学: [
    'Generate this diagram for a primary-school audience.',
    NODE_RULE_EN,
    'Voice: everyday concrete words only. No subject terms, abstract labels, or acronyms.',
  ].join('\n'),
  初中: [
    'Generate this diagram for a middle-school audience.',
    NODE_RULE_EN,
    'Voice: clear everyday language. A few subject words are fine. Do not add a gloss.',
  ].join('\n'),
  高中: [
    'Generate this diagram for a high-school audience.',
    NODE_RULE_EN,
    'Voice: standard subject terms. No popular-science padding.',
  ].join('\n'),
  大学: [
    'Generate this diagram for a university audience.',
    NODE_RULE_EN,
    'Voice: disciplinary terms and theory names. Do not define introductory words.',
  ].join('\n'),
  成人: [
    'Generate this diagram for an adult audience.',
    NODE_RULE_EN,
    'Voice: workplace terms. Little classroom tone.',
  ].join('\n'),
  专家: [
    'Generate this diagram for an expert audience.',
    NODE_RULE_EN,
    'Voice: domain terminology. No definitions and no popular-science wording.',
  ].join('\n'),
}

/**
 * Build generation_instructions text for the selected 学段.
 * Returns undefined when unset so auto-complete stays unchanged.
 * Stages differ in terminology. Node length stays the same.
 */
export function buildEducationStageInstructions(
  stage: EducationStage | null | undefined,
  language: string
): string | undefined {
  if (!stage || !isEducationStage(stage)) {
    return undefined
  }
  const templates = language.toLowerCase().startsWith('zh')
    ? STAGE_INSTRUCTIONS_ZH
    : STAGE_INSTRUCTIONS_EN
  return templates[stage]
}

/** Merge 学段 instructions with optional caller-supplied generation text. */
export function mergeGenerationInstructions(
  stageBlock: string | undefined,
  callerInstructions: string | undefined
): string | undefined {
  const stage = (stageBlock ?? '').trim()
  const caller = (callerInstructions ?? '').trim()
  if (stage && caller) {
    return `${stage}\n\n${caller}`
  }
  if (stage) {
    return stage
  }
  if (caller) {
    return caller
  }
  return undefined
}
