<script setup lang="ts">
/**
 * MindMate collab session list for sidebar — matches ChatHistory row styling.
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ElDropdown, ElDropdownItem, ElDropdownMenu, ElIcon } from 'element-plus'

import { Loading } from '@element-plus/icons-vue'

import { LogOut, MoreHorizontal, Power } from '@lucide/vue'

import CollabLiveBadge from '@/components/social/CollabLiveBadge.vue'
import { useLanguage, useNotifications } from '@/composables'
import {
  embeddedCollabRoomCode,
  setEmbeddedCollabRoomCode,
} from '@/composables/mindmate/mindmateSeminarEmbeddedBridge'
import { dropLiveCollabRoom } from '@/composables/mindmate/mindmateSeminarLiveSession'
import { useSeminarUnreadSummary } from '@/composables/mindmate/useSeminarUnreadSummary'
import { useAuthStore } from '@/stores/auth'
import { authFetch } from '@/utils/api'
import {
  confirmMindmateSeminarLeave,
  confirmMindmateSeminarStop,
} from '@/utils/mindmateSeminarConfirm'
import { leaveSavedMindmateSeminar, saveFinishedSeminar } from '@/utils/mindmateSeminarLibrarySave'
import {
  LOCAL_MINDMATE_COLLAB_SESSIONS_KEY,
  type LocalMindmateSeminarSession,
  MINDMATE_COLLAB_ENDED_CODES_KEY,
  MINDMATE_COLLAB_SESSIONS_CHANGED_EVENT,
  MINDMATE_COLLAB_SESSION_REMOVED_EVENT,
  clearMindmateSeminarCodeUnjoinable,
  formatMindmateSeminarCode,
  isMindmateSeminarCodeUnjoinable,
  loadLocalMindmateSeminarSessions,
  markMindmateSeminarCodeUnjoinable,
  mergeMindmateSeminarSessionLists,
  normalizeMindmateSeminarCode,
  persistLocalMindmateSeminarSessions,
  seminarRowIsCrossSchool,
  trackLocalMindmateSeminarSession,
  wasMindmateSeminarCodeRecentlyEnded,
} from '@/utils/mindmateSeminarSessions'
import {
  removeLocalMindmateSeminarSessionByCode,
  requestMindmateSeminarLeave,
  requestMindmateSeminarStop,
  teardownMindmateSeminarClient,
} from '@/utils/mindmateSeminarTeardown'

const props = withDefaults(
  defineProps<{
    /** Render inside ChatHistory scroll list (no outer chrome). */
    inline?: boolean
  }>(),
  {
    inline: false,
  }
)

const emit = defineEmits<{
  (e: 'visibleChange', visible: boolean): void
}>()

interface CollabSessionRow extends LocalMindmateSeminarSession {
  owner_name: string | null
  participant_count: number
  live?: boolean
}

const route = useRoute()
const router = useRouter()
const { t } = useLanguage()
const notify = useNotifications()
const authStore = useAuthStore()
const { seminarUnreadBySessionId, refreshSeminarUnread } = useSeminarUnreadSummary()

const loading = ref(false)
const orgSessions = ref<CollabSessionRow[]>([])
const localSessions = ref<CollabSessionRow[]>([])

const activeCode = computed(() => {
  const raw = route.query.code
  return typeof raw === 'string' ? raw.replace(/-/g, '').toUpperCase() : null
})

const inMindmateSeminarRoute = computed(() => route.path.startsWith('/mindmate/seminar'))

const mergedSessions = computed(() =>
  mergeMindmateSeminarSessionLists(orgSessions.value, localSessions.value)
)

const isVisible = computed(() => loading.value || mergedSessions.value.length > 0)

watch(
  isVisible,
  (visible) => {
    emit('visibleChange', visible)
  },
  { immediate: true }
)

function normalizeCode(code: string): string {
  return normalizeMindmateSeminarCode(code)
}

function formatCode(code: string): string {
  return formatMindmateSeminarCode(code)
}

function loadLocalSessions(): void {
  localSessions.value = withoutUnjoinableRows(
    loadLocalMindmateSeminarSessions() as CollabSessionRow[]
  )
}

function persistLocalSessions(): void {
  persistLocalMindmateSeminarSessions(localSessions.value)
}

async function seminarCodeIsLive(code: string): Promise<boolean | null> {
  const formatted = formatCode(code)
  try {
    const response = await authFetch(
      `/api/mindmate/seminar/status?code=${encodeURIComponent(formatted)}`
    )
    if (!response.ok) {
      return false
    }
    const status = (await response.json()) as { live?: boolean }
    return Boolean(status.live)
  } catch {
    return null
  }
}

/** A code that failed join stays hidden until status says that same invite is live again. */
async function reviveJoinableCodes(rows: CollabSessionRow[]): Promise<void> {
  const pending = rows.filter((row) => isMindmateSeminarCodeUnjoinable(row.code))
  await Promise.all(
    pending.map(async (row) => {
      const live = await seminarCodeIsLive(row.code)
      if (live === true) {
        clearMindmateSeminarCodeUnjoinable(row.code)
        return
      }
      if (live === false) {
        markMindmateSeminarCodeUnjoinable(row.code)
      }
    })
  )
}

function withoutUnjoinableRows(rows: CollabSessionRow[]): CollabSessionRow[] {
  return rows.filter(
    (row) =>
      !wasMindmateSeminarCodeRecentlyEnded(row.code) && !isMindmateSeminarCodeUnjoinable(row.code)
  )
}

async function pruneStaleLocalSessions(): Promise<void> {
  const orgKeys = new Set(orgSessions.value.map((s) => normalizeCode(s.code)))
  const survivors: CollabSessionRow[] = []
  const dropCodes: string[] = []
  for (const row of localSessions.value) {
    const key = normalizeCode(row.code)
    if (
      wasMindmateSeminarCodeRecentlyEnded(row.code) ||
      isMindmateSeminarCodeUnjoinable(row.code)
    ) {
      dropCodes.push(row.code)
      continue
    }
    if (orgKeys.has(key)) {
      survivors.push({ ...row, live: true })
      continue
    }
    const formatted = formatCode(row.code)
    try {
      const response = await authFetch(
        `/api/mindmate/seminar/status?code=${encodeURIComponent(formatted)}`
      )
      if (!response.ok) {
        dropCodes.push(row.code)
        continue
      }
      const status = (await response.json()) as { live?: boolean }
      if (status.live) {
        survivors.push({ ...row, live: true })
      } else {
        dropCodes.push(row.code)
      }
    } catch {
      survivors.push(row)
    }
  }
  for (const code of dropCodes) {
    dropLiveCollabRoom(code)
  }
  if (survivors.length !== localSessions.value.length) {
    localSessions.value = survivors
    persistLocalSessions()
  }
}

const LIST_REFRESH_DEBOUNCE_MS = 2000
let listRefreshTimer: ReturnType<typeof setTimeout> | null = null
let listFetchInFlight = false

async function fetchSessions(showSpinner = true): Promise<void> {
  if (!authStore.isAuthenticated || listFetchInFlight) return
  listFetchInFlight = true
  if (showSpinner) loading.value = true
  try {
    const response = await authFetch('/api/mindmate/seminar/organization/sessions')
    const hostedRows: CollabSessionRow[] = []
    if (response.ok) {
      const data = await response.json()
      orgSessions.value = ((data.sessions || []) as CollabSessionRow[]).map((row) => ({
        ...row,
        live: true,
      }))
    } else if (response.status !== 429) {
      notify.errorKey('mindgraphLanding.loadOrgSessionsFailed')
    }
    const hostedRes = await authFetch('/api/mindmate/seminar/my/hosted')
    if (hostedRes.ok) {
      const hostedData = await hostedRes.json()
      const listed = (
        Array.isArray(hostedData.sessions)
          ? hostedData.sessions
          : hostedData.session
            ? [hostedData.session]
            : []
      ) as CollabSessionRow[]
      hostedRows.push(...listed.filter((row) => row?.code))
    }
    await reviveJoinableCodes([...orgSessions.value, ...hostedRows])
    orgSessions.value = withoutUnjoinableRows(orgSessions.value)
    const joinableHosted = withoutUnjoinableRows(hostedRows)
    for (const hosted of joinableHosted) {
      trackLocalMindmateSeminarSession(hosted)
    }
    if (joinableHosted.length > 0) {
      loadLocalSessions()
    }
    await pruneStaleLocalSessions()
    void refreshSeminarUnread()
  } catch {
    notify.errorKey('mindgraphLanding.networkError')
  } finally {
    listFetchInFlight = false
    if (showSpinner) loading.value = false
  }
}

function sessionUnread(session: CollabSessionRow): number {
  return seminarUnreadBySessionId.value[session.session_id] || 0
}

function scheduleFetchSessions(): void {
  if (listRefreshTimer != null) {
    clearTimeout(listRefreshTimer)
  }
  listRefreshTimer = setTimeout(() => {
    listRefreshTimer = null
    void fetchSessions(false)
  }, LIST_REFRESH_DEBOUNCE_MS)
}

function evictSessionByCode(code: string): void {
  const key = normalizeCode(code)
  if (!key) {
    return
  }
  orgSessions.value = orgSessions.value.filter((row) => normalizeCode(row.code) !== key)
  localSessions.value = localSessions.value.filter((row) => normalizeCode(row.code) !== key)
}

function onSessionRemoved(event: Event): void {
  const detail = (event as CustomEvent<{ code?: string }>).detail
  evictSessionByCode(String(detail?.code || ''))
  loadLocalSessions()
}

function evictRecentlyEndedRows(): void {
  orgSessions.value = withoutUnjoinableRows(orgSessions.value)
  localSessions.value = withoutUnjoinableRows(localSessions.value)
}

function onStorage(event: StorageEvent): void {
  if (event.key === LOCAL_MINDMATE_COLLAB_SESSIONS_KEY) {
    loadLocalSessions()
  }
  if (
    event.key === LOCAL_MINDMATE_COLLAB_SESSIONS_KEY ||
    event.key === MINDMATE_COLLAB_ENDED_CODES_KEY
  ) {
    evictRecentlyEndedRows()
  }
}

function openSession(row: CollabSessionRow): void {
  const formatted = formatCode(row.code)
  if (isMindmateSeminarCodeUnjoinable(formatted)) {
    evictSessionByCode(formatted)
    notify.errorKey('mindmate.collabJoinFailed')
    return
  }
  if (wasMindmateSeminarCodeRecentlyEnded(formatted)) {
    evictSessionByCode(formatted)
    notify.infoKey('mindmate.collabRoomEndedHost')
    return
  }
  if (route.path === '/mindmate') {
    leaveSavedMindmateSeminar()
    setEmbeddedCollabRoomCode(formatted)
    window.setTimeout(() => {
      void refreshSeminarUnread()
    }, 2500)
    return
  }
  void router.push({ path: '/mindmate/seminar', query: { code: formatted } }).then(() => {
    window.setTimeout(() => {
      void refreshSeminarUnread()
    }, 2500)
  })
}

function isHost(row: CollabSessionRow): boolean {
  if (row.owner_user_id != null) {
    return row.owner_user_id === Number(authStore.user?.id)
  }
  return row.owner_name === authStore.user?.username
}

function isRowActive(row: CollabSessionRow): boolean {
  const key = normalizeCode(row.code)
  if (inMindmateSeminarRoute.value && key === activeCode.value) {
    return true
  }
  if (embeddedCollabRoomCode.value && key === normalizeCode(embeddedCollabRoomCode.value)) {
    return true
  }
  return false
}

async function stopSession(row: CollabSessionRow): Promise<void> {
  const confirmed = await confirmMindmateSeminarStop(t)
  if (!confirmed) {
    return
  }
  const rowKey = normalizeCode(row.code)
  const wasActive =
    rowKey === activeCode.value || rowKey === normalizeCode(embeddedCollabRoomCode.value || '')
  evictSessionByCode(row.code)
  dropLiveCollabRoom(row.code)
  if (wasActive) {
    teardownMindmateSeminarClient(row.code, { removeFromHistory: true })
  } else {
    removeLocalMindmateSeminarSessionByCode(row.code)
  }
  void requestMindmateSeminarStop(row.session_id).then((ok) => {
    if (!ok) {
      notify.errorKey('collab.endFailed')
      if (wasActive && inMindmateSeminarRoute.value) {
        void router.push('/mindmate')
      }
      return
    }
    notify.successKey('mindmate.collabStopped')
    void saveFinishedSeminar(row.session_id).then((outcome) => {
      if (outcome === 'joined') {
        return
      }
      if (outcome === 'saved') {
        notify.successKey('mindmate.collabSaveLibraryDone')
        return
      }
      notify.errorKey('mindmate.collabSaveLibraryFailed')
      if (wasActive && inMindmateSeminarRoute.value) {
        void router.push('/mindmate')
      }
    })
  })
}

async function leaveSession(row: CollabSessionRow): Promise<void> {
  const confirmed = await confirmMindmateSeminarLeave(t)
  if (!confirmed) {
    return
  }
  const rowKey = normalizeCode(row.code)
  const wasActive =
    rowKey === activeCode.value || rowKey === normalizeCode(embeddedCollabRoomCode.value || '')
  evictSessionByCode(row.code)
  dropLiveCollabRoom(row.code)
  if (wasActive) {
    teardownMindmateSeminarClient(row.code, { removeFromHistory: true })
    if (normalizeCode(embeddedCollabRoomCode.value || '') === rowKey) {
      setEmbeddedCollabRoomCode('')
    }
    if (inMindmateSeminarRoute.value) {
      void router.push('/mindmate')
    }
  } else {
    removeLocalMindmateSeminarSessionByCode(row.code)
  }
  const ok = await requestMindmateSeminarLeave(row.session_id)
  if (!ok) {
    notify.errorKey('mindmate.collabLeaveFailed')
    void fetchSessions(false)
    return
  }
  notify.successKey('mindmate.collabLeft')
}

function onHistoryVisibility(): void {
  if (document.visibilityState !== 'visible') return
  void fetchSessions(false)
}

function onSessionsChanged(): void {
  loadLocalSessions()
  scheduleFetchSessions()
}

onMounted(() => {
  loadLocalSessions()
  void fetchSessions(true)
  document.addEventListener('visibilitychange', onHistoryVisibility)
  window.addEventListener(MINDMATE_COLLAB_SESSIONS_CHANGED_EVENT, onSessionsChanged)
  window.addEventListener(MINDMATE_COLLAB_SESSION_REMOVED_EVENT, onSessionRemoved)
  window.addEventListener('storage', onStorage)
})

onUnmounted(() => {
  if (listRefreshTimer != null) {
    clearTimeout(listRefreshTimer)
    listRefreshTimer = null
  }
  document.removeEventListener('visibilitychange', onHistoryVisibility)
  window.removeEventListener(MINDMATE_COLLAB_SESSIONS_CHANGED_EVENT, onSessionsChanged)
  window.removeEventListener(MINDMATE_COLLAB_SESSION_REMOVED_EVENT, onSessionRemoved)
  window.removeEventListener('storage', onStorage)
})
</script>

<template>
  <div
    v-if="isVisible"
    class="mindmate-seminar-history"
    :class="{ 'mindmate-seminar-history--inline': props.inline }"
  >
    <div
      v-if="loading && mergedSessions.length === 0"
      class="flex items-center justify-center py-4"
    >
      <ElIcon class="animate-spin text-stone-400">
        <Loading />
      </ElIcon>
    </div>

    <div
      v-else-if="mergedSessions.length > 0"
      class="group-section"
    >
      <div
        v-for="session in mergedSessions"
        :key="session.session_id"
        class="conversation-item"
        :class="{ active: isRowActive(session) }"
      >
        <button
          type="button"
          class="conv-name conv-name-btn"
          @click="openSession(session)"
        >
          <span
            class="conv-kind"
            :class="seminarRowIsCrossSchool(session) ? 'is-public' : 'is-school'"
          >
            <I18nText
              :k="
                seminarRowIsCrossSchool(session)
                  ? 'mindmate.collabStartSessionPublic'
                  : 'mindmate.collabStartSessionOrg'
              "
              dense
              primary-only
            />
          </span>
          <span class="conv-name-text">
            <template v-if="session.title">{{ session.title }}</template
            ><I18nText
              v-else
              k="mindmate.collabPill"
            />
          </span>
          <span
            v-if="sessionUnread(session) > 0"
            class="conv-unread"
            :aria-label="t('mindmate.seminarUnreadBadge', { n: sessionUnread(session) })"
          >
            {{ sessionUnread(session) > 99 ? '99+' : sessionUnread(session) }}
          </span>
          <CollabLiveBadge
            v-if="session.live"
            :title="t('sidebar.diagramHistory.collabLive')"
          />
        </button>
        <ElDropdown
          trigger="click"
          placement="bottom-end"
          popper-class="user-dropdown-popper"
          class="more-dropdown shrink-0"
          @click.stop
        >
          <button
            type="button"
            class="more-btn"
            @click.stop
          >
            <MoreHorizontal class="w-4 h-4" />
          </button>
          <template #dropdown>
            <ElDropdownMenu class="user-dropdown-menu">
              <ElDropdownItem
                v-if="isHost(session)"
                class="user-dropdown-item--logout"
                @click="stopSession(session)"
              >
                <Power class="w-4 h-4 mr-2" />
                <I18nText k="mindmate.collabEndSeminar" />
              </ElDropdownItem>
              <ElDropdownItem
                v-else
                class="user-dropdown-item--logout"
                @click="leaveSession(session)"
              >
                <LogOut class="w-4 h-4 mr-2" />
                <I18nText k="mindmate.collabLeaveSeminar" />
              </ElDropdownItem>
            </ElDropdownMenu>
          </template>
        </ElDropdown>
      </div>
    </div>
  </div>
</template>

<style scoped>
.mindmate-seminar-history {
  flex-shrink: 0;
  padding: 0 12px 4px;
}

.mindmate-seminar-history--inline {
  padding: 0 0 8px;
  margin-bottom: 4px;
}

.mindmate-seminar-history--inline .group-section {
  margin-bottom: 0;
}

.group-section {
  margin-bottom: 4px;
}

.conversation-item {
  display: flex;
  align-items: center;
  width: 100%;
  padding: 6px 8px;
  border-radius: 6px;
  color: #57534e;
  font-size: 13px;
  text-align: left;
  transition: background-color 0.15s ease;
  cursor: pointer;
  border: none;
  background: transparent;
}

.conversation-item:hover {
  background-color: #f5f5f4;
}

.conversation-item.active {
  background-color: #e7e5e4;
  color: #1c1917;
}

.conv-name {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.conv-name-btn {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  padding: 0;
  border: none;
  background: transparent;
  cursor: pointer;
  text-align: left;
  color: inherit;
  font: inherit;
}

.conv-kind {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  height: 18px;
  padding: 0 5px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 650;
  line-height: 1;
  letter-spacing: 0.02em;
}

.conv-kind.is-school {
  background: #f5f3ff;
  color: #6d28d9;
}

.conv-kind.is-public {
  background: #ecfeff;
  color: #0e7490;
}

.conv-name-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
  color: #1c1917;
}

.conv-unread {
  flex-shrink: 0;
  min-width: 1.125rem;
  padding: 0 0.35rem;
  border-radius: 9999px;
  background: #ef4444;
  color: #fff;
  font-size: 10px;
  font-weight: 700;
  line-height: 1.125rem;
  text-align: center;
}

.more-btn {
  flex-shrink: 0;
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  opacity: 0;
  color: #78716c;
  transition: all 0.15s ease;
  background: transparent;
  border: none;
  cursor: pointer;
}

.conversation-item:hover .more-btn {
  opacity: 1;
}

.more-btn:hover {
  background-color: #e7e5e4;
  color: #1c1917;
}

.more-dropdown {
  flex-shrink: 0;
}
</style>
