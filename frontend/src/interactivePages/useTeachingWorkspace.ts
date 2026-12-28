import { computed, onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'

import { useLanguage } from '@/composables/core/useLanguage'
import { authFetch } from '@/utils/api'
import { courseShareHasExpired, saveLibraryCourseResource } from '@/utils/libraryCourseResources'

import { type PageSource, type PlayerData, themes } from './deck'
import { makeHandout } from './handout'
import { type Publication, isPublication, libraryReply } from './librarySave'
import { pageFile } from './pageHtml'
import { SkillEnvRequired, generatePage } from './pageStream'
import type { PlayerPosition } from './player'
import { teachingPlanModel } from './teachingModel'
import { type SavedTask, createWorkspacePersistence } from './workspacePersistence'
import {
  type AssistantMessage,
  type InstalledSkill,
  buildPlanRequest,
  contextText,
  freshState,
  revisionTitle,
  selectedSkills,
  usedPackages,
} from './workspaceState'

/** Created inside an account-owned effect scope, never inside a view's lifecycle. */
export function createTeachingWorkspace(initial: PageSource | null, saved?: SavedTask) {
  const { t, currentLanguage, promptLanguage } = useLanguage()
  const snapshot = saved?.state ?? freshState(initial)
  const interrupted = snapshot.pendingGeneration
  delete snapshot.pendingGeneration
  const state = ref(snapshot)
  const lifetime = new AbortController()
  const busy = ref<
    'prepare' | 'generate' | 'open' | 'save' | 'delete' | 'download' | 'publish' | 'attach' | ''
  >('')
  const error = ref(interrupted ? t('canvas.web.interrupted') : '')
  const success = ref('')
  const pendingSkillEnv = ref<string[]>([])
  const savedLink = ref<Publication>()
  const previewDraft = ref(
    snapshot.active === -1 && !!snapshot.source && snapshot.revisions.length > 0
  )
  const pane = ref<'resources' | 'outputs' | 'preview'>('preview')
  const playback = shallowRef<PlayerPosition>()
  const active = computed(() => state.value.revisions[state.value.active])
  const title = computed(
    () =>
      state.value.source?.title ||
      state.value.topic.slice(0, 80) ||
      state.value.prompt.trim().slice(0, 80) ||
      state.value.resources[0]?.name ||
      t('canvas.web.new')
  )
  const historyTitle = computed(() => {
    const s = state.value
    const first = s.revisions[0]
    const summary = (first ? first.request || revisionTitle(first) : s.prompt)
      .trim()
      .replace(/\s+/g, ' ')
    const topic = title.value.trim().slice(0, 100)
    return s.source && summary && summary !== topic ? `${topic} · ${summary.slice(0, 90)}` : topic
  })
  const hasInput = computed(() => !!(state.value.prompt.trim() || contextText(state.value).trim()))
  const persistence = createWorkspacePersistence(
    state,
    historyTitle,
    hasInput,
    saved
      ? { id: saved.id, title: saved.title, version: saved.version, updated_at: saved.updated_at }
      : null,
    lifetime.signal
  )
  const { current, dirty, saving, problem, flush: flushDraft } = persistence
  const skills = computed(() => selectedSkills(state.value))
  const pageHtml = computed(() => active.value?.html)
  const offerSave = computed(() => {
    const { messages } = state.value
    const last = messages[messages.length - 1]
    return (
      !!pageHtml.value &&
      active.value.publication === undefined &&
      last?.role === 'assistant' &&
      last.status === 'ready' &&
      last.revision === state.value.active
    )
  })
  const deck = computed(() =>
    pageHtml.value
      ? undefined
      : (active.value?.deck ?? (previewDraft.value ? state.value.source?.draft : undefined))
  )
  const player = computed<PlayerData | null>(() => {
    if (!deck.value) return null
    const theme = active.value?.selection.theme ?? state.value.selection.theme ?? 'orbit'
    const style = skills.value.find((row) => row.style)?.style
    return {
      deck: deck.value,
      theme,
      palette: style?.palette ?? deck.value.palette ?? themes[theme].palette,
      labels: {
        previous: t('canvas.mindMapSlideOverlay.prev'),
        next: t('canvas.mindMapSlideOverlay.next'),
        overview: t('canvas.mindMapSlideOverlay.overview'),
        reveal: t('canvas.web.reveal'),
        notes: t('canvas.web.notes'),
        diagram: t('canvas.web.diagram'),
        back: t('canvas.web.back'),
        fullscreen: t('canvas.zoomControls.fullscreen'),
      },
    }
  })
  let generation: AbortController | undefined
  const generationStartedAt = ref<number>()
  const downloads = new Map<string, number>()
  const hasDraft = computed(
    () =>
      !!(
        current.value ||
        hasInput.value ||
        state.value.selection.skills.length ||
        state.value.resources.length
      )
  )

  watch(
    dirty,
    (value) => {
      if (value) success.value = ''
    },
    { flush: 'sync' }
  )
  watch(success, (message) => {
    if (!message) savedLink.value = undefined
  })
  watch(
    deck,
    () => {
      playback.value = undefined
    },
    { flush: 'sync' }
  )
  onScopeDispose(() => {
    lifetime.abort()
    generation?.abort()
    generation = undefined
    for (const [url, timer] of downloads) {
      window.clearTimeout(timer)
      URL.revokeObjectURL(url)
    }
    downloads.clear()
  })

  function attach(source: PageSource | null) {
    if (state.value.revisions.length) return
    previewDraft.value = false
    state.value.source = source
  }

  function toggleSkill(row: InstalledSkill) {
    error.value = ''
    const { selection, packages } = state.value
    const index = selection.skills.findIndex((item) => item.id === row.id)
    if (index !== -1) {
      selection.skills.splice(index, 1)
      state.value.packages = usedPackages(state.value)
    } else if (selection.skills.length >= 3) {
      error.value = t('canvas.web.limit')
    } else {
      if (!packages.some((item) => item.id === row.id)) packages.push(row)
      selection.skills.push({ id: row.id, preset: 0 })
    }
  }

  async function attachText(input: HTMLInputElement) {
    const file = input.files?.[0]
    input.value = ''
    if (!file || busy.value || lifetime.signal.aborted) return
    busy.value = 'attach'
    error.value = ''
    try {
      if (!/\.(md|txt)$/i.test(file.name) || file.size > 80000) throw new Error('file')
      const text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()).trim()
      if (lifetime.signal.aborted) return
      const outline = [contextText(state.value), `${file.name}\n${text}`]
        .filter(Boolean)
        .join('\n\n')
      if (!text || text.includes('\0') || outline.length > 20000) {
        throw new Error('text')
      }
      const id = crypto.randomUUID()
      state.value.resources.push({ id, name: file.name, text })
      state.value.selection.files.push(id)
    } catch {
      if (!lifetime.signal.aborted) error.value = t('canvas.web.invalidResource')
    } finally {
      busy.value = ''
    }
  }

  function detachText(id: string) {
    const s = state.value
    s.selection.files = s.selection.files.filter((fileId) => fileId !== id)
    if (!s.revisions.length) s.resources = s.resources.filter((file) => file.id !== id)
  }

  function restore(index: number) {
    success.value = ''
    state.value.active = index
    previewDraft.value = index === -1
    // The diagram draft has no stored selection. Keep the live composer choices.
    const selection = index >= 0 ? state.value.revisions[index]?.selection : undefined
    if (selection) {
      state.value.selection = JSON.parse(JSON.stringify(selection))
      state.value.packages = usedPackages(state.value)
    }
    error.value = ''
  }

  async function save(copy = false) {
    if (busy.value) return
    const latestOnly = problem.value === 'tooLarge'
    if (copy && latestOnly && !window.confirm(t('canvas.web.keepLatest'))) return
    error.value = ''
    busy.value = 'save'
    try {
      const ok = copy ? await persistence.saveCopy(latestOnly) : await flushDraft(true)
      if (ok) success.value = t('editor.savedSuccess')
    } finally {
      busy.value = ''
    }
  }

  function finishTiming(assistant: AssistantMessage) {
    if (generationStartedAt.value === undefined) return
    assistant.elapsedMs = Math.round(performance.now() - generationStartedAt.value)
    generationStartedAt.value = undefined
  }

  function cancel() {
    if (!generation || busy.value !== 'generate') return
    generation.abort()
    generation = undefined
    const { messages } = state.value
    const last = messages[messages.length - 1]
    if (last?.role === 'assistant' && last.revision === undefined) {
      last.status = 'stopped'
      finishTiming(last)
    }
    delete state.value.pendingGeneration
    // Let the single writer clear the marker even if the preparation PUT is still in flight.
    void flushDraft()
    busy.value = ''
  }

  async function generate() {
    if (lifetime.signal.aborted || busy.value || problem.value || !hasInput.value) return
    const plan = buildPlanRequest(
      state.value,
      promptLanguage.value,
      teachingPlanModel(state.value.selection.model),
      persistence.taskId.value
    )
    if (plan.outline.length > 20000) {
      error.value = t('canvas.web.invalidResource')
      return
    }
    error.value = ''
    success.value = ''
    if (plan.skill_ids.length) {
      busy.value = 'prepare'
      try {
        const needed = await authFetch(
          `/api/teaching-workspace/skill-env/needed?skill_ids=${plan.skill_ids.join(',')}`,
          { signal: lifetime.signal }
        )
        if (!needed.ok) throw new Error('Skill lookup failed')
        const { missing } = await needed.json()
        lifetime.signal.throwIfAborted()
        if (!Array.isArray(missing) || !missing.every((name) => typeof name === 'string' && name)) {
          throw new Error('Invalid skill requirements')
        }
        if (missing.length) {
          pendingSkillEnv.value = missing
          return
        }
      } catch {
        if (!lifetime.signal.aborted) error.value = t('canvas.web.loadFailed')
        return
      } finally {
        busy.value = ''
      }
    }
    pendingSkillEnv.value = []
    busy.value = 'generate'
    generationStartedAt.value = performance.now()
    const controller = new AbortController()
    generation = controller
    const { signal } = controller
    const { prompt, active: parent } = state.value
    // Freeze the inherited canvas choice for subsequent restores and branches.
    state.value.selection.model ??= plan.model
    const selection = JSON.parse(JSON.stringify(state.value.selection))
    const assistant = reactive<AssistantMessage>({
      role: 'assistant',
      tools: [],
      status: plan.previous ? 'revising' : 'building',
    })
    // Distinguish a retry of one PUT from two tabs starting the same prompt.
    state.value.pendingGeneration = crypto.randomUUID()
    state.value.messages.push(
      { role: 'user', text: plan.instruction || plan.title, parent },
      assistant
    )
    let prepared = false
    try {
      prepared = await flushDraft(true)
      if (signal.aborted) return
      if (!prepared) {
        state.value.messages.splice(-2)
        return
      }
      const result = await generatePage(plan, signal, (step) => {
        if (generation !== controller || signal.aborted) return
        if ('status' in step) assistant.status = step.status
        else if ('page' in step) {
          assistant.page = step.page
          assistant.total = step.total
        } else if (!assistant.tools.includes(step.tool)) assistant.tools.push(step.tool)
      })
      if (signal.aborted) return
      const s = state.value
      if (!s.source && !s.topic) s.topic = plan.instruction || result.title
      if (result.tokens) assistant.tokens = result.tokens
      s.revisions.push({
        html: result.html,
        title: result.title,
        request: plan.instruction,
        parent,
        selection,
      })
      s.active = s.revisions.length - 1
      assistant.revision = s.active
      assistant.status = 'ready'
      if (s.prompt === prompt) s.prompt = ''
      pane.value = 'preview'
    } catch (cause) {
      if (!signal.aborted) {
        assistant.status = 'failed'
        if (cause instanceof SkillEnvRequired) {
          pendingSkillEnv.value = cause.missing
          state.value.messages.splice(-2)
        } else error.value = t('canvas.web.failed')
      }
    } finally {
      if (generation === controller && !lifetime.signal.aborted) {
        finishTiming(assistant)
        busy.value = 'save'
        delete state.value.pendingGeneration
        if (prepared) await flushDraft()
        busy.value = ''
        generation = undefined
      }
    }
  }

  async function submit(canPublish: boolean) {
    if (busy.value || lifetime.signal.aborted) return
    const reply = libraryReply(state.value.prompt, canPublish && offerSave.value)
    if (!reply) return generate()
    if (reply === 'decline') {
      active.value.publication = null
      state.value.prompt = ''
      return
    }
    if (!canPublish || (!pageHtml.value && !player.value)) {
      error.value = t(canPublish ? 'canvas.web.needPage' : 'canvas.web.libraryUnavailable')
      return
    }
    await publish('publish', true)
  }

  async function publish(action: 'download' | 'publish', fromChat = false) {
    const { signal } = lifetime
    const output = pageHtml.value || player.value
    if (signal.aborted || busy.value || !output) return
    const revision = pageHtml.value ? active.value : undefined
    error.value = ''
    success.value = ''
    busy.value = action
    let uploading = false
    try {
      let file: File
      let title: string
      if (typeof output === 'string') {
        title = revisionTitle(active.value)
        file = pageFile(output, title)
      } else {
        let template = ''
        if (state.value.source) {
          const response = await authFetch('/api/teaching-workspace/canvas-template', { signal })
          if (signal.aborted) return
          if (!response.ok) throw new Error('template')
          template = await response.text()
        }
        if (signal.aborted) return
        title = output.deck.title
        file = makeHandout(template, state.value.source, output, currentLanguage.value)
      }
      if (action === 'publish') {
        uploading = true
        let receipt = revision?.publication
        if (!receipt || courseShareHasExpired(receipt.expiresAt)) {
          const result = await saveLibraryCourseResource({ file, title, workspace: true, signal })
          if (signal.aborted) return
          if (!result) throw new Error('upload')
          receipt = { path: result.share_path, expiresAt: result.share_expires_at ?? null }
          if (!isPublication(receipt)) throw new Error('share path')
          if (revision) revision.publication = receipt
        }
        if (fromChat) state.value.prompt = ''
        savedLink.value = { ...receipt }
        success.value = t('canvas.web.saved')
        if (dirty.value && !problem.value) await flushDraft()
      } else {
        const link = document.createElement('a')
        const url = URL.createObjectURL(file)
        link.href = url
        link.download = file.name
        downloads.set(
          url,
          window.setTimeout(() => {
            downloads.delete(url)
            URL.revokeObjectURL(url)
          }, 30000)
        )
        link.click()
      }
    } catch {
      if (signal.aborted) return
      error.value = t(
        uploading ? 'sidebar.resource.courseResourceUploadFailed' : 'canvas.web.exportFailed'
      )
    } finally {
      busy.value = ''
    }
  }

  return {
    state,
    problem,
    pane,
    playback,
    current,
    busy,
    generationStartedAt,
    error,
    success,
    pendingSkillEnv,
    savedLink,
    offerSave,
    dirty,
    saving,
    hasDraft,
    previewDraft,
    title,
    hasInput,
    skills,
    player,
    pageHtml,
    flushDraft,
    attach,
    attachText,
    detachText,
    toggleSkill,
    restore,
    save,
    submit,
    generate,
    publish,
    cancel,
  }
}
