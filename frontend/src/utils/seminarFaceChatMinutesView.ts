/**
 * Post-recording minutes studio: speaker filters, generation steps, and mind-map nodes.
 */
import { collectTurnSpeakerIds } from '@/utils/faceChatSpeakerMap'
import type { SeminarSummaryCardModel } from '@/utils/mindmateSeminarCards'
import type { FaceChatMinutesModel, FaceChatMinutesTodo } from '@/utils/seminarFaceChatReview'
import { type VoiceNotesTurn, speakerDisplayName } from '@/utils/voiceNotesTranscript'

export type FaceChatStudioTab = 'minutes' | 'timeline' | 'mindmap'

export type FaceChatGenerateStepId = 'verbatim' | 'minutes' | 'timeline' | 'mindmap'

export type FaceChatGenerateStepStatus = 'done' | 'running' | 'queued'

export type FaceChatGenerateStep = {
  id: FaceChatGenerateStepId
  status: FaceChatGenerateStepStatus
}

export type FaceChatMindmapNode = {
  id: string
  label: string
  children: FaceChatMindmapNode[]
}

export function faceChatStudioSpeakers(
  turns: readonly VoiceNotesTurn[],
  labelForSpeakerId: (speakerId: number) => string
): Array<{ speakerId: number; label: string }> {
  return collectTurnSpeakerIds(turns).map((speakerId) => ({
    speakerId,
    label: speakerDisplayName(labelForSpeakerId(speakerId)),
  }))
}

export function faceChatStudioTurns(
  turns: readonly VoiceNotesTurn[],
  speakerId: number | null
): VoiceNotesTurn[] {
  return turns.filter((turn) => {
    if (!turn.text.trim() || turn.live) return false
    if (speakerId === null) return true
    return turn.speakerId === speakerId
  })
}

export function faceChatActiveTurnIndex(
  turns: readonly VoiceNotesTurn[],
  currentMs: number
): number {
  let active = -1
  for (let index = 0; index < turns.length; index += 1) {
    if (turns[index].startTime <= currentMs) active = index
    else break
  }
  return active
}

export function faceChatGenerateSteps(input: {
  generating: boolean
  minutesReady: boolean
  timelineReady: boolean
  mindmapReady: boolean
}): FaceChatGenerateStep[] {
  const minutesStatus: FaceChatGenerateStepStatus = input.minutesReady
    ? 'done'
    : input.generating
      ? 'running'
      : 'queued'
  const timelineStatus: FaceChatGenerateStepStatus = input.timelineReady
    ? 'done'
    : input.minutesReady || input.generating
      ? 'running'
      : 'queued'
  const mindmapStatus: FaceChatGenerateStepStatus = input.mindmapReady
    ? 'done'
    : input.generating || input.minutesReady
      ? 'running'
      : 'queued'
  return [
    { id: 'verbatim', status: 'done' },
    { id: 'minutes', status: minutesStatus },
    { id: 'timeline', status: timelineStatus },
    { id: 'mindmap', status: mindmapStatus },
  ]
}

export function faceChatGeneratePercent(steps: readonly FaceChatGenerateStep[]): number {
  const weight = { done: 1, running: 0.45, queued: 0 }
  const total = steps.reduce((sum, step) => sum + weight[step.status], 0)
  return Math.max(8, Math.min(99, Math.round((total / steps.length) * 100)))
}

export function faceChatSummaryBlurb(model: SeminarSummaryCardModel | null): string {
  if (!model) return ''
  if (model.body.trim()) return model.body.trim()
  if (model.consensus.length) return model.consensus.join(' ')
  return model.topic.trim()
}

export function faceChatMinutesConclusions(model: FaceChatMinutesModel | null): string[] {
  if (!model) return []
  const card = model.sections.find(
    (section) => section.titleKey === 'mindmate.faceChat.conclusions'
  )
  if (card?.bullets.length) return card.bullets.filter(Boolean)
  return model.sections
    .flatMap((section) => section.bullets)
    .filter(Boolean)
    .slice(0, 4)
}

export function faceChatMinutesTodos(model: FaceChatMinutesModel | null): FaceChatMinutesTodo[] {
  if (!model) return []
  return model.sections.flatMap((section) => section.todos ?? []).filter((todo) => todo.text.trim())
}

export function faceChatMinutesPlainText(
  model: FaceChatMinutesModel | null,
  sectionTitle: (titleKey: string, titleText: string) => string
): string {
  if (!model) return ''
  const blocks = [model.title.trim(), model.summary.trim()]
  for (const section of model.sections) {
    const heading = sectionTitle(section.titleKey, section.titleText)
    const lines = [
      heading,
      ...section.bullets.map((item) => `· ${item}`),
      ...(section.blocks ?? []).flatMap((block) => [
        block.title,
        ...block.bullets.map((item) => `· ${item}`),
      ]),
      ...(section.steps ?? []).map((step) =>
        [step.when, step.who, step.text].filter(Boolean).join(' ')
      ),
      ...(section.todos ?? []).map((todo) =>
        todo.owner ? `· ${todo.text} @${todo.owner}` : `· ${todo.text}`
      ),
    ].filter(Boolean)
    if (lines.length) blocks.push(lines.join('\n'))
  }
  return blocks.filter(Boolean).join('\n\n')
}

export function faceChatMinutesMarkdown(
  model: FaceChatMinutesModel | null,
  sectionTitle: (titleKey: string, titleText: string) => string
): string {
  if (!model) return ''
  const blocks = [
    model.title.trim() ? `# ${model.title.trim()}` : '',
    model.speakers.trim() ? model.speakers.trim() : '',
    model.summary.trim(),
  ]
  for (const section of model.sections) {
    const heading = sectionTitle(section.titleKey, section.titleText)
    const lines = [
      heading ? `## ${heading}` : '',
      ...section.bullets.map((item) => `- ${item}`),
      ...(section.blocks ?? []).flatMap((block) => [
        block.title ? `### ${block.title}` : '',
        ...block.bullets.map((item) => `- ${item}`),
      ]),
      ...(section.steps ?? []).map(
        (step) => `- ${[step.when, step.who, step.text].filter(Boolean).join(' ')}`
      ),
      ...(section.todos ?? []).map((todo) =>
        todo.owner ? `- ${todo.text} @${todo.owner}` : `- ${todo.text}`
      ),
    ].filter(Boolean)
    if (lines.length) blocks.push(lines.join('\n'))
  }
  return blocks.filter(Boolean).join('\n\n')
}

function mindmapBranch(id: string, label: string, items: string[]): FaceChatMindmapNode | null {
  if (!items.length) return null
  return {
    id,
    label,
    children: items.map((item, index) => ({ id: `${id}-${index}`, label: item, children: [] })),
  }
}

export function faceChatMindmapFromSummary(
  model: SeminarSummaryCardModel | null,
  fallbackTitle: string,
  labels: { points: string; tasks: string; quotes: string }
): FaceChatMindmapNode {
  const title = model?.topic.trim() || fallbackTitle
  const children = [
    mindmapBranch('points', labels.points, model?.consensus.filter(Boolean) ?? []),
    mindmapBranch('tasks', labels.tasks, model?.tasks.filter(Boolean) ?? []),
    mindmapBranch('quotes', labels.quotes, model?.quotes.filter(Boolean) ?? []),
  ].filter((node): node is FaceChatMindmapNode => node != null)
  return { id: 'root', label: title, children }
}

export function faceChatMindmapFromMinutes(
  model: FaceChatMinutesModel | null,
  fallbackTitle: string,
  labels: { points: string; tasks: string; quotes: string },
  quotes: string[] = []
): FaceChatMindmapNode {
  const title = model?.title.trim() || fallbackTitle
  const children = [
    mindmapBranch('points', labels.points, faceChatMinutesConclusions(model)),
    mindmapBranch(
      'tasks',
      labels.tasks,
      faceChatMinutesTodos(model).map((todo) =>
        todo.owner ? `${todo.text} @${todo.owner}` : todo.text
      )
    ),
    mindmapBranch('quotes', labels.quotes, quotes.filter(Boolean)),
  ].filter((node): node is FaceChatMindmapNode => node != null)
  return { id: 'root', label: title, children }
}
