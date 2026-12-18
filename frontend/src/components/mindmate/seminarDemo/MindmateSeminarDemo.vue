<script setup lang="ts">
/**
 * Read-only replay inside the real seminar shell: transcript rows, composer, and task pane.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import mindgraphLogo from '@/assets/mindgraph-logo-md.png'
import MindmateSeminarBriefStrip from '@/components/mindmate/MindmateSeminarBriefStrip.vue'
import MindmateSeminarComposerTools from '@/components/mindmate/MindmateSeminarComposerTools.vue'
import MindmateSeminarDocViewer from '@/components/mindmate/MindmateSeminarDocViewer.vue'
import MindmateSeminarMessageRow from '@/components/mindmate/MindmateSeminarMessageRow.vue'
import MindmateSeminarTaskPane from '@/components/mindmate/MindmateSeminarTaskPane.vue'
import MindmateInput from '@/components/panels/mindmate/MindmateInput.vue'
import { useLanguage } from '@/composables'
import {
  closeSeminarChrome,
  seminarDocFullscreen,
  seminarDocViewerOpen,
  seminarHighlights,
  seminarServerArtifacts,
  seminarSpectator,
  setSeminarLiveMessages,
} from '@/composables/mindmate/mindmateSeminarChrome'
import { setSeminarGroupRoster } from '@/composables/mindmate/seminarGroupRoster'
import { useMindMateBranding } from '@/composables/mindmate/useMindMateBranding'
import type { MindmateSeminarMessage } from '@/composables/mindmate/useMindmateSeminar'
import { clearSeminarFaces, pinSeminarRoster } from '@/composables/mindmate/useMindmateSeminarFaces'
import { useAuthStore } from '@/stores'
import type { MindmateMentionCandidate } from '@/utils/mindmateMention'
import { seminarBriefRoleLabel } from '@/utils/mindmateSeminarBrief'
import { seminarMinutesMessage } from '@/utils/mindmateSeminarCards'
import {
  forgetSharedCanvasDiagramPreview,
  rememberSharedCanvasDiagramPreview,
} from '@/utils/mindmateSeminarDiagramLibrary'
import {
  type SeminarBackgroundFile,
  forgetSeminarLocalDocuments,
  rememberSeminarLocalDocument,
} from '@/utils/mindmateSeminarFolder'
import type { SeminarGroupMember } from '@/utils/mindmateSeminarGroup'
import type { SeminarHighlight } from '@/utils/mindmateSeminarHighlights'

import {
  SEMINAR_DEMO_DIAGRAM_ID,
  SEMINAR_DEMO_DIAGRAM_TITLE,
  seminarDemoDiagramMarker,
  seminarDemoDiagramSpec,
} from './seminarDemoDiagram'
import { SEMINAR_DEMO_TOOLS_REPLY } from './seminarDemoReplies'
import {
  SEMINAR_DEMO_ARTIFACTS,
  SEMINAR_DEMO_DOCUMENTS,
  SEMINAR_DEMO_GOALS,
  SEMINAR_DEMO_HIGHLIGHTS,
  SEMINAR_DEMO_ITEMS,
  SEMINAR_DEMO_PEOPLE,
  SEMINAR_DEMO_RESOURCES,
  SEMINAR_DEMO_SESSION_ID,
  SEMINAR_DEMO_TITLE,
  type SeminarDemoBlock,
  type SeminarDemoPerson,
  seminarDemoBriefContent,
} from './seminarDemoScript'

const { t } = useLanguage()
const authStore = useAuthStore()
const { displayName: mindmateName, avatarUrl: mindmateAvatarUrl } = useMindMateBranding('md')
const inputPlaceholder = computed(() =>
  t('mindmate.collabInputPlaceholderSeminar', '发送消息或@MindMate ')
)
const inputText = ref('')
const mindmateTagged = ref(false)
const mindgraphTagged = ref(false)
const scrollEl = ref<HTMLElement | null>(null)
const documentBodies = ref<Record<string, Blob>>({})
const selfUserId = computed(() => Number(authStore.user?.id) || 0)

const peopleById = new Map(SEMINAR_DEMO_PEOPLE.map((person) => [person.id, person]))

function personOf(id: string): SeminarDemoPerson {
  const person = peopleById.get(id)
  if (!person) {
    return SEMINAR_DEMO_PEOPLE[0]
  }
  return person
}

function atBeijing(clock: string): string {
  return `2026-03-18T${clock}:00+08:00`
}

function agentContent(blocks: readonly SeminarDemoBlock[]): string {
  const summary = blocks.find((block) => block.type === 'summary')
  if (summary && summary.type === 'summary') {
    return seminarMinutesMessage({
      scope: 'full',
      body: '',
      topic: SEMINAR_DEMO_TITLE,
      timeRange: '14:06–14:21',
      speakers: SEMINAR_DEMO_PEOPLE.filter((person) => person.role !== 'observer').map(
        (person) => ({
          name: person.name,
          role: person.role,
        })
      ),
      observers: SEMINAR_DEMO_PEOPLE.filter((person) => person.role === 'observer').map(
        (person) => person.name
      ),
      goals: SEMINAR_DEMO_GOALS.map((goal) => ({ goal, status: 'met' as const })),
      consensus: summary.lines.map((line) => `${line.label}：${line.text}`),
      open: [],
      materials: [...SEMINAR_DEMO_RESOURCES],
      tasks: summary.lines.filter((line) => line.label === '路径').map((line) => line.text),
      quotes: SEMINAR_DEMO_HIGHLIGHTS.map((item) => item.quote),
      author: '教研助手',
      structured: true,
    })
  }
  return blocks
    .map((block) => {
      if (block.type === 'text') {
        return block.text
      }
      if (block.type === 'diagram') {
        return seminarDemoDiagramMarker()
      }
      return ''
    })
    .filter((part) => part.length > 0)
    .join('\n\n')
}

interface DemoMessageRow {
  kind: 'message'
  key: string
  message: MindmateSeminarMessage
  agentName: string
  agentAvatar: string
  showTime: boolean
}

interface DemoNoticeRow {
  kind: 'notice'
  key: string
  text: string
}

const briefContent = computed(() =>
  seminarDemoBriefContent({
    topic: t('mindmate.home.brief.topic'),
    goals: t('mindmate.home.brief.goals'),
    participants: t('mindmate.home.brief.participants'),
    resources: t('mindmate.home.brief.resources'),
    visibility: t('mindmate.home.brief.visibilityNetwork'),
    roleLabel: (role) => seminarBriefRoleLabel(role, (key) => t(key)),
  })
)

const scriptTranscript = computed(() => {
  const rows: Array<DemoMessageRow | DemoNoticeRow> = [
    {
      kind: 'message',
      key: 'brief',
      showTime: false,
      agentName: mindmateName.value,
      agentAvatar: mindmateAvatarUrl.value,
      message: {
        id: 0,
        role: 'user',
        content: briefContent.value,
        sender_user_id: 9101,
        username: '王老师',
        created_at: atBeijing('14:05'),
      },
    },
  ]
  let messageId = 1
  let previousClock = ''
  for (const item of SEMINAR_DEMO_ITEMS) {
    if (item.kind === 'notice') {
      rows.push({ kind: 'notice', key: item.id, text: item.text })
      continue
    }
    const showTime = item.time !== previousClock
    previousClock = item.time
    if (item.kind === 'speech') {
      const person = personOf(item.who)
      const message: MindmateSeminarMessage = {
        id: messageId,
        role: 'user',
        content: item.text,
        sender_user_id: person.userId,
        username: person.name,
        created_at: atBeijing(item.time),
      }
      rows.push({
        kind: 'message',
        key: item.id,
        message,
        agentName: mindmateName.value,
        agentAvatar: mindmateAvatarUrl.value,
        showTime,
      })
    } else {
      const message: MindmateSeminarMessage = {
        id: messageId,
        role: 'assistant',
        content: agentContent(item.blocks),
        created_at: atBeijing(item.time),
      }
      rows.push({
        kind: 'message',
        key: item.id,
        message,
        agentName: item.agent === 'mindgraph' ? 'MindGraph' : mindmateName.value,
        agentAvatar: item.agent === 'mindgraph' ? mindgraphLogo : mindmateAvatarUrl.value,
        showTime,
      })
    }
    messageId += 1
  }
  return rows
})

const demoMessages = computed(() =>
  scriptTranscript.value.flatMap((row) => (row.kind === 'message' ? [row.message] : []))
)

const members = computed<SeminarGroupMember[]>(() =>
  SEMINAR_DEMO_PEOPLE.map((person) => ({
    userId: person.userId,
    name: person.name,
    avatar: null,
    role: person.role,
    online: true,
    isOwner: person.role === 'leader',
    isLeader: person.role === 'leader',
    pending: false,
    joinedAt: '2026-03-18T06:00:00+08:00',
    lastSeenAt: null,
    organizationId: person.userId,
    organizationName: person.organizationName,
  }))
)

function rememberDemoDiagram(): void {
  rememberSharedCanvasDiagramPreview({
    diagramId: SEMINAR_DEMO_DIAGRAM_ID,
    title: SEMINAR_DEMO_DIAGRAM_TITLE,
    diagramType: 'double_bubble_map',
    spec: seminarDemoDiagramSpec(),
  })
}

function seedChrome(): void {
  rememberDemoDiagram()
  setSeminarGroupRoster({
    members: members.value,
    ownerUserId: 9101,
    leaderUserId: 9101,
    sessionId: SEMINAR_DEMO_SESSION_ID,
    visibility: 'network',
    crossSchool: true,
  })
  pinSeminarRoster(
    SEMINAR_DEMO_PEOPLE.map((person) => ({
      userId: person.userId,
      name: person.name,
      avatar: null,
    }))
  )
  const highlights: SeminarHighlight[] = SEMINAR_DEMO_HIGHLIGHTS.map((item) => {
    const person = SEMINAR_DEMO_PEOPLE.find((row) => row.name === item.author)
    const source = scriptTranscript.value.find(
      (row) => row.kind === 'message' && row.key === item.sourceId
    )
    return {
      id: item.id,
      text: item.quote,
      authorName: item.author,
      topic: SEMINAR_DEMO_TITLE,
      messageId: source && source.kind === 'message' ? (source.message.id ?? null) : null,
      createdAt: '2026-03-18T06:10:00+08:00',
      createdByUserId: person?.userId ?? null,
      createdByName: item.author,
      messageAt: '2026-03-18T06:10:00+08:00',
    }
  })
  seminarHighlights.value = highlights
  const artifacts: SeminarBackgroundFile[] = SEMINAR_DEMO_ARTIFACTS.map((item) => ({
    id: item.id,
    filename: item.title,
    contentType: item.kind === 'doc' ? 'text/markdown' : 'image/png',
    sizeBytes: item.kind === 'doc' ? new TextEncoder().encode(SEMINAR_DEMO_TOOLS_REPLY).length : 0,
    uploaderName: item.by,
    pinned: false,
    pinnedAt: null,
    createdAt: '2026-03-18T06:20:00+08:00',
    sourceMessageId: null,
    listed: true,
    artifact: true,
    kind: '',
    diagramId: item.kind === 'diagram' ? SEMINAR_DEMO_DIAGRAM_ID : null,
  }))
  seminarServerArtifacts.value = artifacts
  const pathFile = artifacts.find((file) => file.id === 'a-path')
  if (pathFile) {
    rememberSeminarLocalDocument(SEMINAR_DEMO_SESSION_ID, pathFile, SEMINAR_DEMO_TOOLS_REPLY)
  }
  seminarSpectator.value = true
  for (const file of demoShelfFiles.value) {
    const source = SEMINAR_DEMO_DOCUMENTS.find((item) => item.id === file.id)
    const body = documentBodies.value[file.id]
    if (body && body.size > 0) {
      rememberSeminarLocalDocument(SEMINAR_DEMO_SESSION_ID, file, body)
    } else if (source) {
      rememberSeminarLocalDocument(SEMINAR_DEMO_SESSION_ID, file, source.text)
    }
  }
  setSeminarLiveMessages(demoMessages.value)
}

const demoShelfFiles = computed<SeminarBackgroundFile[]>(() =>
  SEMINAR_DEMO_DOCUMENTS.map((file) => ({
    id: file.id,
    filename: file.filename,
    contentType: file.contentType,
    sizeBytes: documentBodies.value[file.id]?.size ?? new TextEncoder().encode(file.text).length,
    uploaderName: file.uploaderName,
    pinned: false,
    pinnedAt: null,
    createdAt: '2026-03-18T06:00:00+08:00',
    sourceMessageId: null,
    listed: true,
    artifact: false,
    kind: '',
    diagramId: null,
  }))
)

async function loadDemoDocuments(): Promise<void> {
  const loaded: Record<string, Blob> = {}
  await Promise.all(
    SEMINAR_DEMO_DOCUMENTS.map(async (file) => {
      if (!file.sourceUrl) {
        return
      }
      try {
        const response = await fetch(file.sourceUrl)
        if (!response.ok) {
          return
        }
        const bytes = await response.arrayBuffer()
        loaded[file.id] = new Blob([bytes], { type: file.contentType })
      } catch {
        return
      }
    })
  )
  documentBodies.value = loaded
}

const mentionCandidates = computed((): MindmateMentionCandidate[] => {
  const agentName = mindmateName.value.trim() || 'MindMate'
  const agent: MindmateMentionCandidate = {
    id: 'agent-mindmate',
    name: agentName,
    avatar: '✨',
    kind: 'agent',
  }
  const people = members.value.map((member) => ({
    id: `user-${member.userId}`,
    name: member.name,
    avatar: member.avatar,
    kind: 'user' as const,
  }))
  return [agent, ...people]
})

function setAgentTag(kind: 'mindmate' | 'mindgraph', active?: boolean): void {
  if (!active) {
    if (kind === 'mindmate') {
      mindmateTagged.value = false
    } else {
      mindgraphTagged.value = false
    }
    return
  }
  mindmateTagged.value = kind === 'mindmate'
  mindgraphTagged.value = kind === 'mindgraph'
}

function locateBrief(): void {
  const card = scrollEl.value?.querySelector('[data-seminar-brief-card]')
  card?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

watch(demoMessages, (messages) => {
  setSeminarLiveMessages(messages)
})

closeSeminarChrome()
clearSeminarFaces()
seedChrome()

onMounted(() => {
  void loadDemoDocuments().then(() => {
    seedChrome()
  })
})

onBeforeUnmount(() => {
  forgetSeminarLocalDocuments(SEMINAR_DEMO_SESSION_ID)
  forgetSharedCanvasDiagramPreview(SEMINAR_DEMO_DIAGRAM_ID)
  closeSeminarChrome()
  clearSeminarFaces()
})
</script>

<template>
  <div class="seminar-demo-embed">
    <div
      class="mindmate-seminar-room mindmate-seminar-room--embedded flex flex-col flex-1 min-h-0 min-w-0 overflow-hidden"
    >
      <div class="mindmate-seminar-room__main flex flex-col flex-1 min-h-0 min-w-0">
        <MindmateSeminarBriefStrip
          :topic="SEMINAR_DEMO_TITLE"
          :goals="[...SEMINAR_DEMO_GOALS]"
          @locate="locateBrief"
        />

        <div class="mindmate-seminar-room__messages">
          <div
            ref="scrollEl"
            class="mindmate-seminar-room__messages-scroll"
          >
            <div class="mindmate-seminar-room__messages-inner">
              <template
                v-for="row in scriptTranscript"
                :key="row.key"
              >
                <p
                  v-if="row.kind === 'notice'"
                  class="mm-highlight-notice"
                >
                  <span>{{ row.text }}</span>
                </p>
                <MindmateSeminarMessageRow
                  v-else
                  :message="row.message"
                  :is-own="row.message.sender_user_id === selfUserId"
                  :agent-name="row.agentName"
                  :agent-avatar-url="row.agentAvatar"
                  :session-id="SEMINAR_DEMO_SESSION_ID"
                  :show-time="row.showTime"
                  showcase
                  :live="true"
                />
              </template>
            </div>
          </div>
        </div>

        <div class="mindmate-seminar-room__input shrink-0 mt-auto min-w-0 w-full">
          <div class="mindmate-seminar-room__input-inner">
            <p class="seminar-demo-readonly">
              <I18nText k="mindmate.seminarDemo.readonly" />
            </p>
            <MindmateInput
              :input-text="inputText"
              mode="fullpage"
              seminar-composer
              :show-file-upload="false"
              :placeholder="inputPlaceholder"
              enable-mentions
              :mention-candidates="mentionCandidates"
              :seminar-mindmate-tag="mindmateTagged"
              :seminar-mindgraph-tag="mindgraphTagged"
              :seminar-agent-name="mindmateName"
              @update:input-text="inputText = $event"
              @clear-seminar-tag="setAgentTag"
            >
              <template #seminarTools>
                <MindmateSeminarComposerTools
                  showcase
                  :agent-name="mindmateName"
                  @mindmate-tag="setAgentTag('mindmate', $event)"
                  @mindgraph-tag="setAgentTag('mindgraph', $event)"
                />
              </template>
            </MindmateInput>
          </div>
        </div>
      </div>
    </div>

    <aside
      v-if="seminarDocViewerOpen"
      class="seminar-demo-doc"
      :class="{ 'is-full': seminarDocFullscreen }"
    >
      <MindmateSeminarDocViewer :session-id="SEMINAR_DEMO_SESSION_ID" />
    </aside>

    <MindmateSeminarTaskPane
      preview
      :session-id="SEMINAR_DEMO_SESSION_ID"
      :members="members"
      :preview-files="demoShelfFiles"
    />
  </div>
</template>

<style scoped>
.seminar-demo-embed {
  position: relative;
  display: flex;
  flex: 1 1 auto;
  flex-direction: row;
  min-width: 0;
  min-height: 0;
  width: 100%;
  overflow: hidden;
  background: #f7f8fa;
}

.seminar-demo-doc {
  display: flex;
  flex: 0 1 42%;
  min-width: 0;
  min-height: 0;
  background: #fff;
  border-left: 1px solid #eceef3;
}

.seminar-demo-doc :deep(.mm-doc-viewer) {
  flex: 1 1 auto;
  width: 100%;
}

.seminar-demo-doc.is-full {
  position: absolute;
  inset: 0;
  z-index: 40;
  flex: 1 1 auto;
}

.mindmate-seminar-room {
  position: relative;
  display: flex;
  flex: 1 1 0;
  flex-direction: column;
  width: auto;
  min-width: 0;
  min-height: 0;
  background: #f7f8fa;
}

.seminar-demo-embed :deep(.mm-task-pane) {
  flex: 0 0 auto;
}

.seminar-demo-embed :deep(.mm-task-pane__drawer) {
  flex: 0 0 20rem;
  width: 20rem;
  min-width: min(20rem, 42vw);
  max-width: min(20rem, 42vw);
}

.mindmate-seminar-room__main {
  position: relative;
}

.mindmate-seminar-room__messages {
  flex: 1 1 0;
  min-height: 0;
  min-width: 0;
  width: 100%;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  background: #f7f8fa;
}

.mindmate-seminar-room__messages-scroll {
  flex: 1 1 0;
  min-height: 0;
  min-width: 0;
  width: 100%;
  overflow-x: hidden;
  overflow-y: auto;
}

.mindmate-seminar-room__messages-inner {
  width: 100%;
  min-width: 0;
  margin: 0;
  padding: 1.25rem 1.25rem 1.75rem;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.mm-highlight-notice {
  display: flex;
  justify-content: center;
  margin: 8px 0 2px;
}

.mm-highlight-notice span {
  display: inline-block;
  max-width: 100%;
  padding: 6px 14px;
  border-radius: 8px;
  background: #e7edfb;
  color: #5c6eb5;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.4;
}

.seminar-demo-readonly {
  width: 90%;
  max-width: 90%;
  margin: 0 auto 8px;
  padding: 6px 12px;
  box-sizing: border-box;
  border-radius: 8px;
  background: #fff7ed;
  color: #c2410c;
  text-align: center;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
}

.mindmate-seminar-room__input-inner {
  width: 100%;
  min-width: 0;
  margin: 0;
  padding: 0.75rem 20px 1.25rem;
  box-sizing: border-box;
}

.mindmate-seminar-room__input :deep(.input-area-fullpage) {
  padding: 0;
  width: 90% !important;
  max-width: 90% !important;
  margin: 0 auto !important;
}

.mindmate-seminar-room__input :deep(.input-container-fullpage) {
  width: 100%;
  max-width: none;
  border-radius: 18px;
  border-color: #e9e5ff;
  background: #fff;
  box-shadow: 0 8px 24px rgba(109, 94, 252, 0.08);
}
</style>
