import { type Deck, type PageSource, type Theme, themes } from './deck'
import { type Publication, isPublication } from './librarySave'
import { PAGE_HTML_LIMIT, isPageHtml } from './pageHtml'
import { fitSkillGuidance } from './skillGuidance'
import type { ImportedSkill } from './skillImport'
import { isTeachingModel } from './teachingModel'

export interface InstalledSkill {
  id: string
  name: string
  skill: ImportedSkill & {
    catalog?: { slug: string; version: string; publisher: string; namespace?: string }
  }
}

export interface TaskEntry {
  id: string
  title: string
  updated_at: string
  version: number
}

export interface Resource {
  id: string
  name: string
  text: string
}

export interface Selection {
  skills: { id: string; preset: number }[]
  files: string[]
  /** Only used to render slides from older workspace snapshots. */
  theme?: Theme
  model?: string
}

export interface Revision {
  request: string
  deck?: Deck
  html?: string
  /** Omitted until answered; null means the teacher declined the save prompt. */
  publication?: Publication | null
  title?: string
  selection: Selection
  parent: number
}

export const agentTools = [
  'read_prompt',
  'read_diagram',
  'read_skill',
  'consult_mindmate',
  'mindmate_unavailable',
  'list_skill_files',
  'run_skill_script',
  'read_skill_file',
  'skill_install_unavailable',
  'connector_tool',
] as const
export const agentStatuses = [
  'building',
  'revising',
  'consulting',
  'planning',
  'retrying',
  'installing',
  'ready',
] as const
export type AgentTool = (typeof agentTools)[number]
export type AgentStatus = (typeof agentStatuses)[number]

export interface UserMessage {
  role: 'user'
  text: string
  parent: number
}

export interface AssistantMessage {
  role: 'assistant'
  tools: AgentTool[]
  status: AgentStatus | 'stopped' | 'failed'
  /** Page-by-page generation progress. Omitted until the planner names the pages. */
  page?: number
  total?: number
  /** The HTML lives only in revisions, never in the conversation. */
  revision?: number
  /** Total tokens spent on this turn. Omitted when the provider reported none. */
  tokens?: number
  /** Wall time for this generation, excluding the final draft save. */
  elapsedMs?: number
}

export interface WorkspaceState {
  /** A saved input is recoverable, never a request to repeat a paid generation. */
  pendingGeneration?: string
  source: PageSource | null
  topic: string
  prompt: string
  selection: Selection
  packages: InstalledSkill[]
  resources: Resource[]
  messages: (UserMessage | AssistantMessage)[]
  revisions: Revision[]
  active: number
}

export function freshState(source: PageSource | null): WorkspaceState {
  return {
    source,
    topic: '',
    prompt: '',
    resources: [],
    packages: [],
    messages: [],
    revisions: [],
    active: -1,
    selection: { skills: [], files: [] },
  }
}

export function usedPackages(state: WorkspaceState, revisions = state.revisions) {
  const used = new Set(state.selection.skills.map((row) => row.id))
  for (const revision of revisions) {
    for (const { id } of revision.selection.skills) used.add(id)
  }
  return state.packages.filter((item) => used.has(item.id))
}

/** Only keep bundles used by the draft or a retained revision. Never trim history implicitly. */
export function compactState(state: WorkspaceState, currentOnly = false): WorkspaceState {
  // active === -1 is the diagram draft, not JavaScript's last-element index.
  const index = state.active >= 0 ? state.active : state.revisions.length - 1
  const current = state.revisions[index]
  const revisions = currentOnly ? (current ? [{ ...current, parent: -1 }] : []) : state.revisions
  const files = new Set([...state.selection.files, ...(current?.selection.files ?? [])])
  return {
    ...state,
    revisions,
    messages: currentOnly ? retainedMessages(state, index) : state.messages,
    active: currentOnly ? revisions.length - 1 : state.active,
    packages: usedPackages(state, revisions),
    resources: currentOnly ? state.resources.filter((file) => files.has(file.id)) : state.resources,
  }
}

export function selectedSkills(state: WorkspaceState, selection = state.selection) {
  return selection.skills.flatMap(({ id, preset }) => {
    const row = state.packages.find((item) => item.id === id)
    return row ? [{ ...row, preset, style: row.skill.styles[preset] }] : []
  })
}

export function contextText(state: WorkspaceState) {
  const files = state.resources.filter((file) => state.selection.files.includes(file.id))
  return [
    state.source?.outline || state.topic,
    ...files.map((file) => `${file.name}\n${file.text}`),
  ]
    .filter(Boolean)
    .join('\n\n')
}

/** Reserve room for every selected skill and its preset within the page request limit. */
export function buildPlanRequest(
  state: WorkspaceState,
  language: string,
  model = 'qwen3.8-flash',
  sessionId?: string
) {
  const skills = selectedSkills(state)
  const budget = Math.floor(23000 / Math.max(1, skills.length))
  const guidance = skills.map(({ skill, style }) => {
    const header = `${skill.name}\n${style?.guidance || ''}\n`
    return fitSkillGuidance(header + skill.guidance, budget)
  })
  const instruction = state.prompt.trim()
  const outline = contextText(state) || instruction
  const previous = state.revisions[state.active]?.html ?? ''
  return {
    title: (
      state.source?.title ||
      state.topic ||
      instruction ||
      state.resources[0]?.name ||
      ''
    ).slice(0, 200),
    outline,
    language,
    skill: guidance.join('\n\n'),
    skill_ids: skills.map(({ id }) => id),
    ...(sessionId ? { session_id: sessionId } : {}),
    instruction,
    previous: previous.slice(0, PAGE_HTML_LIMIT),
    has_diagram: !!state.source?.outline.trim(),
    model,
  }
}

export function revisionTitle(version: Revision) {
  return version.title || version.deck?.title || ''
}

function revisionMessages(version: Revision, revision: number): WorkspaceState['messages'] {
  return [
    { role: 'user', text: version.request || revisionTitle(version), parent: version.parent },
    { role: 'assistant', tools: [], status: 'ready', revision },
  ]
}

/** Failed turns mean a version's pair isn't necessarily at twice its revision index. */
function retainedMessages(state: WorkspaceState, index: number): WorkspaceState['messages'] {
  if (index < 0) return []
  const turn = conversation(state).find(({ assistant }) => assistant.revision === index)
  if (!turn) return revisionMessages({ ...state.revisions[index], parent: -1 }, 0)
  return [
    { ...turn.user, parent: -1 },
    { ...turn.assistant, tools: [...turn.assistant.tools], revision: 0 },
  ]
}

export function conversation(state: WorkspaceState) {
  const turns: { user: UserMessage; assistant: AssistantMessage; version?: Revision }[] = []
  for (let i = 0; i < state.messages.length; i += 2) {
    const user = state.messages[i]
    const assistant = state.messages[i + 1]
    if (user?.role === 'user' && assistant?.role === 'assistant') {
      const version =
        assistant.revision === undefined ? undefined : state.revisions[assistant.revision]
      turns.push({ user, assistant, version })
    }
  }
  return turns
}

function restoreMessages(state: WorkspaceState) {
  if (state.messages === undefined) {
    state.messages = state.revisions.flatMap(revisionMessages)
    if (state.pendingGeneration) {
      state.messages.push(
        {
          role: 'user',
          text:
            state.prompt.trim() ||
            state.source?.title ||
            state.topic ||
            state.resources[0]?.name ||
            '',
          parent: state.active,
        },
        { role: 'assistant', tools: [], status: 'stopped' }
      )
    }
    return
  }
  if (!Array.isArray(state.messages)) throw new Error('Invalid workspace messages')
  const turns = conversation(state)
  if (turns.length * 2 !== state.messages.length) throw new Error('Invalid message pair')
  // Failed attempts have no output. Completed ones must reference every revision in order.
  let next = 0
  for (const [index, { user, assistant, version }] of turns.entries()) {
    if (
      typeof user.text !== 'string' ||
      !Number.isInteger(user.parent) ||
      user.parent < -1 ||
      user.parent >= next ||
      !Array.isArray(assistant.tools) ||
      !assistant.tools.every((tool) => agentTools.includes(tool)) ||
      new Set(assistant.tools).size !== assistant.tools.length ||
      (assistant.tokens !== undefined &&
        (!Number.isSafeInteger(assistant.tokens) || assistant.tokens < 1)) ||
      (assistant.elapsedMs !== undefined &&
        (!Number.isSafeInteger(assistant.elapsedMs) || assistant.elapsedMs < 0))
    )
      throw new Error('Invalid workspace message')
    if (assistant.revision !== undefined) {
      if (
        !version ||
        assistant.revision !== next ||
        version.parent !== user.parent ||
        assistant.status !== 'ready'
      )
        throw new Error('Invalid message output')
      next++
    } else if (assistant.status !== 'failed' && assistant.status !== 'stopped') {
      if (
        !state.pendingGeneration ||
        index !== turns.length - 1 ||
        !agentStatuses.includes(assistant.status)
      )
        throw new Error('Invalid pending message')
      assistant.status = 'stopped'
    }
  }
  if (next !== state.revisions.length) throw new Error('Missing message output')
}

function isDeck(deck: Deck) {
  return (
    typeof deck?.title === 'string' &&
    typeof deck.subtitle === 'string' &&
    Array.isArray(deck.slides) &&
    deck.slides.length > 0 &&
    deck.slides.every(
      (slide) =>
        typeof slide?.title === 'string' &&
        typeof slide.notes === 'string' &&
        ['cards', 'steps', 'compare', 'question', 'spotlight'].includes(slide.layout) &&
        Array.isArray(slide.items) &&
        slide.items.every((item: unknown) => typeof item === 'string')
    )
  )
}

export function isInstalledSkill(item: InstalledSkill) {
  return (
    typeof item?.id === 'string' &&
    typeof item.name === 'string' &&
    typeof item.skill?.name === 'string' &&
    typeof item.skill.guidance === 'string' &&
    Array.isArray(item.skill.styles) &&
    item.skill.styles.every(
      (style) => typeof style?.name === 'string' && typeof style.guidance === 'string'
    )
  )
}

function validSelection(state: WorkspaceState, selection: Selection) {
  return (
    Array.isArray(selection?.files) &&
    (selection.theme === undefined || Object.keys(themes).includes(selection.theme)) &&
    selection.files.every((id) => state.resources.some((file) => file.id === id)) &&
    Array.isArray(selection.skills) &&
    selection.skills.length <= 3 &&
    selection.skills.every((entry) => {
      const row = state.packages.find((item) => item.id === entry?.id)
      return (
        row &&
        Number.isInteger(entry.preset) &&
        (entry.preset === 0 || !!row.skill.styles[entry.preset])
      )
    }) &&
    (selection.model === undefined || isTeachingModel(selection.model))
  )
}

export function restoreState(state: WorkspaceState) {
  if (
    typeof state?.prompt !== 'string' ||
    typeof state.topic !== 'string' ||
    (state.pendingGeneration !== undefined &&
      (typeof state.pendingGeneration !== 'string' || !state.pendingGeneration)) ||
    !Array.isArray(state.revisions) ||
    !Array.isArray(state.resources) ||
    !state.resources.every(
      (file) =>
        typeof file?.id === 'string' &&
        typeof file.text === 'string' &&
        typeof file.name === 'string'
    ) ||
    !Array.isArray(state.packages) ||
    !state.packages.every(isInstalledSkill) ||
    !validSelection(state, state.selection) ||
    !Number.isInteger(state.active) ||
    state.active < -1 ||
    state.active >= state.revisions.length ||
    (state.active === -1 && state.revisions.length > 0 && !state.source) ||
    !state.revisions.every(
      (version, index) =>
        (version?.publication == null || isPublication(version.publication)) &&
        ((version?.html === undefined && isDeck(version?.deck as Deck)) ||
          (isPageHtml(version?.html) &&
            (version.deck === undefined || isDeck(version.deck)) &&
            (version.title === undefined || typeof version.title === 'string'))) &&
        validSelection(state, version.selection) &&
        typeof version.request === 'string' &&
        Number.isInteger(version.parent) &&
        version.parent >= -1 &&
        version.parent < index
    ) ||
    (state.source !== null &&
      (!isDeck(state.source?.draft) ||
        typeof state.source.type !== 'string' ||
        !state.source.spec ||
        typeof state.source.spec !== 'object' ||
        Array.isArray(state.source.spec) ||
        typeof state.source.outline !== 'string' ||
        typeof state.source.title !== 'string'))
  ) {
    throw new Error('Invalid workspace state')
  }
  // Earlier snapshots stored a manual MindMate override on each branch.
  for (const selection of [
    state.selection,
    ...state.revisions.map((version) => version.selection),
  ]) {
    if ('mindmate' in selection) delete selection.mindmate
  }
  restoreMessages(state)
  return state
}
