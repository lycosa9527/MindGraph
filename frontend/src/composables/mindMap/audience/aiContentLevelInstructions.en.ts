/**
 * Native English expertise-level templates. Do not assemble these from Chinese slots.
 */
import type { AiContentLevelId } from '@/config/aiContentLevels'

const NODE_RULE = [
  'Nodes: every node is a highly compressed phrase (a noun or noun phrase).',
  'Never a full sentence or an explanation.',
  'Keep the same length at every level; levels differ only in the terms.',
].join(' ')

export const MIND_MAP_AUDIENCE_EN: Record<AiContentLevelId, string | undefined> = {
  general: undefined,
  primary: [
    'Write this content for a primary-school classroom.',
    NODE_RULE,
    'Voice: everyday concrete words only — no jargon, abstract labels, or acronyms.',
    'Assume: daily life only. Do not assume any subject background.',
    'Depth: choose things a child can point to, and examples. No mechanisms, taxonomies, or cause-and-effect chains.',
  ].join('\n'),
  junior: [
    'Write this content for a middle-school classroom.',
    NODE_RULE,
    'Voice: clear everyday language. A few subject words are fine. Do not add a gloss.',
    'Assume: general compulsory-education knowledge. Do not assume high-school specialization.',
    'Depth: choose what it is, a simple grouping, or a direct use. Few debates or theoretical models.',
  ].join('\n'),
  senior: [
    'Write this content for a high-school classroom.',
    NODE_RULE,
    'Voice: standard subject terminology is fine. Skip popular-science padding.',
    'Assume: common high-school concepts in the subject.',
    'Depth: name cause and effect, contrast, and conditions of use with subject terms. Not a university paper.',
  ].join('\n'),
  university: [
    'Write this content for a university course.',
    NODE_RULE,
    'Voice: disciplinary and academic terms. Do not define introductory words.',
    'Assume: undergraduate literacy and the basics of the field.',
    'Depth: choose names for mechanisms, evidence, limits, models, or schools. No K–12 lesson tone.',
  ].join('\n'),
  adult: [
    'Write this content for adult professionals at work.',
    NODE_RULE,
    'Voice: clear and professional. Little classroom tone.',
    'Assume: workplace common sense. Do not assume a school-stage ladder.',
    'Depth: choose terms for scenarios, decisions, and trade-offs. Few theorems or exam points.',
  ].join('\n'),
  expert: [
    'Write this content for an expert peer.',
    NODE_RULE,
    'Voice: domain terminology. No popular-science opening.',
    'Assume: a colleague in the field.',
    'Depth: choose terms for mechanisms, bounds, disagreements, and counterexamples. No definitions, analogy stories, or teaching scaffolds.',
  ].join('\n'),
}
