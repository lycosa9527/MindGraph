/**
 * Native Chinese 专业程度 templates. Do not assemble these from English slots.
 */
import type { AiContentLevelId } from '@/config/aiContentLevels'

const NODE_RULE =
  '节点：每个节点只写高度概括的短语（名词或名词短语），禁止完整句子和解释。各专业程度字数同一量级，差异只在术语。'

export const MIND_MAP_AUDIENCE_ZH: Record<AiContentLevelId, string | undefined> = {
  general: undefined,
  primary: [
    '请按「小学」专业程度生成内容。',
    NODE_RULE,
    '用语：只用日常具体词，禁止术语、抽象概念名和英文缩写。',
    '前提：只假设生活常识，不假设任何学科基础。',
    '深度：只选能指认的事物和例子；不要原理、分类框架或因果链。',
  ].join('\n'),
  junior: [
    '请按「初中」专业程度生成内容。',
    NODE_RULE,
    '用语：清晰白话；可少量学科词，不另加解释。',
    '前提：假设义务教育常识，不假设高中专项。',
    '深度：选「是什么、简单分类、直接用途」；少选争议与理论模型。',
  ].join('\n'),
  senior: [
    '请按「高中」专业程度生成内容。',
    NODE_RULE,
    '用语：可用规范学科用语，少科普铺垫。',
    '前提：假设高中该科常见概念。',
    '深度：用因果、对比、适用条件对应的学科术语命名；不要大学论文腔。',
  ].join('\n'),
  university: [
    '请按「大学」专业程度生成内容。',
    NODE_RULE,
    '用语：用学科术语与理论视角，不必解释入门词。',
    '前提：假设本科通识与该科基础。',
    '深度：选机制、证据、限度、模型或流派的名称；避免中小学教案口吻。',
  ].join('\n'),
  adult: [
    '请按「成人」专业程度生成内容。',
    NODE_RULE,
    '用语：清晰专业，少课堂口吻。',
    '前提：假设职场常识，不假设学历阶梯。',
    '深度：选场景、决策、利弊对应的术语；少选定理与考点。',
  ].join('\n'),
  expert: [
    '请按「专家」专业程度生成内容。',
    NODE_RULE,
    '用语：领域术语，禁止科普开场。',
    '前提：假设同行背景。',
    '深度：选机制、边界、争议、反例对应的术语；不要定义、类比故事或教学脚手架。',
  ].join('\n'),
}
