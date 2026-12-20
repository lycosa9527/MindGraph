<script setup lang="ts">
/**
 * WPS-style collaboration panel: toggle, dedicated link, permission, and people.
 */
import { computed, onUnmounted, ref, watch } from 'vue'

import {
  Check,
  ChevronDown,
  ChevronRight,
  Link2,
  Loader2,
  Lock,
  Mail,
  QrCode,
  Search,
  Settings,
  Users,
  X,
} from '@lucide/vue'

import CanvasDiagramShareEmail from '@/components/canvas/CanvasDiagramShareEmail.vue'
import CanvasDiagramShareSendTab from '@/components/canvas/CanvasDiagramShareSendTab.vue'
import I18nText from '@/components/common/I18nText.vue'
import { bindCanvasCoveringOverlay } from '@/components/common/swissGlassStack'
import { useLanguage, useNotifications } from '@/composables'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'
import {
  type DiagramShareAccess,
  type DiagramShareAudience,
  type DiagramSharePermission,
  composeShareLinkPermission,
  diagramShareDisplayUrl,
  diagramShareUrl,
  isDiagramSharePermission,
  shareLinkAccess,
  shareLinkAudience,
  shareLinkCollabOn,
} from '@/utils/diagramShareLink'

import './canvasDiagramSharePanel.css'

const open = defineModel<boolean>({ required: true })

const props = defineProps<{
  diagramId: string
}>()

interface ShareCollaborator {
  id: number
  name: string
  can_edit: boolean
}

interface ShareCandidate {
  id: number
  name: string
}

type ShareMenu = 'audience' | 'access' | `person-${number}` | null

const AVATAR_TONES = [
  { bg: '#dbeafe', fg: '#1d4ed8' },
  { bg: '#fce7f3', fg: '#be185d' },
  { bg: '#dcfce7', fg: '#15803d' },
  { bg: '#ffedd5', fg: '#c2410c' },
  { bg: '#ede9fe', fg: '#6d28d9' },
  { bg: '#e0f2fe', fg: '#0369a1' },
] as const

const { t } = useLanguage()
const notify = useNotifications()
const savedDiagramsStore = useSavedDiagramsStore()
bindCanvasCoveringOverlay(() => open.value)

const loading = ref(false)
const saving = ref(false)
const candidatesLoading = ref(false)
const permission = ref<DiagramSharePermission>('specified')
const lastLinkPermission = ref<DiagramSharePermission>('org_view')
const sharePath = ref('')
const ownerName = ref('')
const collaborators = ref<ShareCollaborator[]>([])
const query = ref('')
const candidates = ref<ShareCandidate[]>([])
const selected = ref<number[]>([])
const showQr = ref(false)
const showEmail = ref(false)
const managePeople = ref(false)
const sendOpen = ref(true)
const openMenu = ref<ShareMenu>(null)

let searchTimer: ReturnType<typeof setTimeout> | null = null
let requestGen = 0
let candidateGen = 0

const shareUrl = computed(() => (sharePath.value ? diagramShareUrl(sharePath.value) : ''))
const displayUrl = computed(() => diagramShareDisplayUrl(shareUrl.value))
const qrSrc = computed(() =>
  shareUrl.value ? `/api/qrcode?data=${encodeURIComponent(shareUrl.value)}&size=180` : ''
)
const collabOn = computed(() => shareLinkCollabOn(permission.value))
const audience = computed(() => shareLinkAudience(permission.value))
const access = computed(() => shareLinkAccess(permission.value))
const audienceKey = computed(() =>
  audience.value === 'anyone' ? 'canvas.share.audience.anyone' : 'canvas.share.audience.org'
)
const accessKey = computed(() =>
  access.value === 'edit' ? 'canvas.share.canEdit' : 'canvas.share.canView'
)

function clearSearchTimer(): void {
  if (searchTimer) {
    clearTimeout(searchTimer)
    searchTimer = null
  }
}

function avatarStyle(name: string): { background: string; color: string } {
  let hash = 0
  for (let i = 0; i < name.length; i += 1) {
    hash = (hash * 31 + name.charCodeAt(i)) >>> 0
  }
  const tone = AVATAR_TONES[hash % AVATAR_TONES.length]
  return { background: tone.bg, color: tone.fg }
}

function initialOf(name: string): string {
  return name.trim().slice(0, 1) || '·'
}

function closePanel(): void {
  open.value = false
}

function toggleMenu(menu: ShareMenu): void {
  openMenu.value = openMenu.value === menu ? null : menu
}

function onOverlayPointer(event: PointerEvent): void {
  const target = event.target as HTMLElement | null
  if (!target?.closest('.share-dd')) openMenu.value = null
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') closePanel()
}

async function loadPanel(): Promise<void> {
  const gen = ++requestGen
  loading.value = true
  try {
    const response = await authFetch(`/api/diagrams/${props.diagramId}/share-link`)
    if (gen !== requestGen) return
    if (response.status === 404) {
      notify.warningKey('canvas.share.ownerOnly')
      open.value = false
      return
    }
    if (!response.ok) {
      notify.errorKey('canvas.share.loadFailed')
      open.value = false
      return
    }
    const data = (await response.json()) as {
      token?: string
      permission?: string
      path?: string
      owner?: { name?: string }
      collaborators?: ShareCollaborator[]
    }
    sharePath.value = data.path || (data.token ? `/l/${data.token}` : '')
    permission.value = isDiagramSharePermission(data.permission || '')
      ? (data.permission as DiagramSharePermission)
      : 'specified'
    if (shareLinkCollabOn(permission.value)) lastLinkPermission.value = permission.value
    ownerName.value = data.owner?.name || ''
    collaborators.value = data.collaborators ?? []
    selected.value = collaborators.value.map((person) => person.id)
  } finally {
    if (gen === requestGen) loading.value = false
  }
}

async function loadCandidates(): Promise<void> {
  const gen = ++candidateGen
  candidatesLoading.value = true
  try {
    const params = new URLSearchParams()
    if (query.value.trim()) params.set('q', query.value.trim())
    const suffix = params.toString() ? `?${params.toString()}` : ''
    const response = await authFetch(`/api/diagrams/${props.diagramId}/share-candidates${suffix}`)
    if (gen !== candidateGen) return
    if (!response.ok) {
      candidates.value = []
      return
    }
    const data = (await response.json()) as { items: ShareCandidate[] }
    candidates.value = data.items
  } finally {
    if (gen === candidateGen) candidatesLoading.value = false
  }
}

async function changePermission(next: string): Promise<void> {
  if (!isDiagramSharePermission(next) || next === permission.value) return
  saving.value = true
  try {
    const response = await authFetch(`/api/diagrams/${props.diagramId}/share-link`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ permission: next }),
    })
    if (!response.ok) {
      notify.errorKey('canvas.share.saveFailed')
      return
    }
    const data = (await response.json()) as {
      permission?: string
      collaborators?: ShareCollaborator[]
    }
    if (isDiagramSharePermission(data.permission || '')) {
      permission.value = data.permission as DiagramSharePermission
    }
    if (shareLinkCollabOn(permission.value)) lastLinkPermission.value = permission.value
    collaborators.value = data.collaborators ?? collaborators.value
    selected.value = collaborators.value.map((person) => person.id)
  } finally {
    saving.value = false
  }
}

async function setCollab(next: boolean): Promise<void> {
  if (next === collabOn.value) return
  await changePermission(next ? lastLinkPermission.value : 'specified')
}

async function setAudience(next: DiagramShareAudience): Promise<void> {
  openMenu.value = null
  await changePermission(composeShareLinkPermission(next, access.value))
}

async function setAccess(next: DiagramShareAccess): Promise<void> {
  openMenu.value = null
  await changePermission(composeShareLinkPermission(audience.value, next))
}

async function copyLink(): Promise<void> {
  if (!shareUrl.value) return
  try {
    await navigator.clipboard.writeText(shareUrl.value)
    notify.successKey('canvas.share.copied')
  } catch {
    notify.errorKey('canvas.share.copyFailed')
  }
}

async function setCanEdit(person: ShareCollaborator, canEdit: boolean): Promise<void> {
  openMenu.value = null
  const response = await authFetch(`/api/diagrams/${props.diagramId}/shares/${person.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ can_edit: canEdit }),
  })
  if (!response.ok) {
    notify.errorKey('canvas.share.saveFailed')
    return
  }
  person.can_edit = canEdit
}

async function removePerson(person: ShareCollaborator): Promise<void> {
  openMenu.value = null
  saving.value = true
  const next = collaborators.value.filter((item) => item.id !== person.id).map((item) => item.id)
  const ok = await savedDiagramsStore.replaceDiagramShares(props.diagramId, next)
  saving.value = false
  if (!ok) {
    notify.errorKey('canvas.share.saveFailed')
    return
  }
  notify.successKey('canvas.share.removed')
  await loadPanel()
}

function toggle(id: number): void {
  if (selected.value.includes(id)) {
    selected.value = selected.value.filter((item) => item !== id)
    return
  }
  selected.value = [...selected.value, id]
}

async function send(): Promise<void> {
  saving.value = true
  const ok = await savedDiagramsStore.replaceDiagramShares(props.diagramId, selected.value)
  saving.value = false
  if (!ok) {
    notify.errorKey('canvas.share.saveFailed')
    return
  }
  notify.successKey('canvas.share.sent')
  managePeople.value = false
  query.value = ''
  await loadPanel()
}

watch(open, (visible) => {
  if (!visible) {
    clearSearchTimer()
    requestGen += 1
    candidateGen += 1
    showQr.value = false
    showEmail.value = false
    managePeople.value = false
    sendOpen.value = true
    openMenu.value = null
    window.removeEventListener('keydown', onKeydown)
    return
  }
  query.value = ''
  window.addEventListener('keydown', onKeydown)
  void loadPanel()
  void loadCandidates()
})

watch(query, () => {
  if (!open.value) return
  clearSearchTimer()
  searchTimer = setTimeout(() => {
    searchTimer = null
    void loadCandidates()
  }, 300)
})

onUnmounted(() => {
  clearSearchTimer()
  requestGen += 1
  candidateGen += 1
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="share-overlay"
      @pointerdown.self="closePanel"
    >
      <div
        class="share-sheet"
        role="dialog"
        aria-modal="true"
        :aria-label="t('canvas.share.ribbon')"
        @pointerdown="onOverlayPointer"
      >
        <header class="share-sheet__head">
          <h2 class="share-sheet__title">
            <I18nText k="canvas.share.ribbon" />
          </h2>
          <button
            type="button"
            class="share-sheet__close"
            :aria-label="t('canvas.mindMapSideToolbar.closePanel')"
            @click="closePanel"
          >
            <X class="share-icon" />
          </button>
        </header>

        <div
          v-if="loading"
          class="share-loading"
        >
          <Loader2 class="share-loading__icon" />
          <I18nText k="canvas.share.loading" />
        </div>

        <div
          v-else
          class="share-panel"
        >
          <section class="share-card">
            <div class="share-toggle-row">
              <span class="share-toggle-row__label">
                <Users class="share-icon" />
                <I18nText k="canvas.share.collabToggle" />
              </span>
              <button
                type="button"
                class="share-switch"
                :class="{ 'share-switch--on': collabOn }"
                role="switch"
                :aria-checked="collabOn"
                :aria-label="t('canvas.share.collabToggle')"
                :disabled="saving"
                @click="setCollab(!collabOn)"
              >
                <span class="share-switch__knob" />
              </button>
            </div>

            <template v-if="collabOn">
              <div class="share-link">
                <Link2 class="share-icon share-icon--muted" />
                <span
                  class="share-link__url"
                  :title="shareUrl"
                  >{{ displayUrl }}</span
                >
                <button
                  type="button"
                  class="share-copy"
                  :disabled="!shareUrl || saving"
                  @click="copyLink"
                >
                  <I18nText k="canvas.share.copyLink" />
                </button>
              </div>
            </template>

            <div class="share-methods">
              <button
                v-if="collabOn"
                type="button"
                class="share-method"
                :class="{ 'share-method--on': showQr }"
                @click="showQr = !showQr"
              >
                <span class="share-method__icon">
                  <QrCode class="share-icon" />
                </span>
                <I18nText k="canvas.share.qr" />
              </button>
              <button
                type="button"
                class="share-method"
                :class="{ 'share-method--on': showEmail }"
                @click="showEmail = !showEmail"
              >
                <span class="share-method__icon">
                  <Mail class="share-icon" />
                </span>
                <I18nText k="canvas.share.email" />
              </button>
            </div>

            <div
              v-if="collabOn && showQr && qrSrc"
              class="share-qr"
            >
              <img
                :src="qrSrc"
                :alt="t('canvas.share.qr')"
                class="share-qr__img"
              />
              <p class="share-qr__hint">
                <I18nText k="canvas.share.scanHint" />
              </p>
            </div>

            <CanvasDiagramShareEmail
              v-if="showEmail"
              :diagram-id="diagramId"
              @sent="loadPanel"
            />
          </section>

          <section
            v-if="collabOn"
            class="share-card"
          >
            <div class="share-perm-row">
              <span class="share-perm-row__label">
                <Lock class="share-icon" />
                <I18nText k="canvas.share.linkPermission" />
              </span>
              <div class="share-dd">
                <button
                  type="button"
                  class="share-dd__btn"
                  :disabled="saving"
                  @click="toggleMenu('audience')"
                >
                  <I18nText :k="audienceKey" />
                  <ChevronDown class="share-chevron" />
                </button>
                <ul
                  v-if="openMenu === 'audience'"
                  class="share-dd__menu"
                >
                  <li>
                    <button
                      type="button"
                      class="share-dd__item"
                      @click="setAudience('org')"
                    >
                      <I18nText k="canvas.share.audience.org" />
                      <Check
                        v-if="audience === 'org'"
                        class="share-dd__check"
                      />
                    </button>
                  </li>
                  <li>
                    <button
                      type="button"
                      class="share-dd__item"
                      @click="setAudience('anyone')"
                    >
                      <I18nText k="canvas.share.audience.anyone" />
                      <Check
                        v-if="audience === 'anyone'"
                        class="share-dd__check"
                      />
                    </button>
                  </li>
                </ul>
              </div>
              <div class="share-dd">
                <button
                  type="button"
                  class="share-dd__btn"
                  :disabled="saving"
                  @click="toggleMenu('access')"
                >
                  <I18nText :k="accessKey" />
                  <ChevronDown class="share-chevron" />
                </button>
                <ul
                  v-if="openMenu === 'access'"
                  class="share-dd__menu"
                >
                  <li>
                    <button
                      type="button"
                      class="share-dd__item"
                      @click="setAccess('view')"
                    >
                      <I18nText k="canvas.share.canView" />
                      <Check
                        v-if="access === 'view'"
                        class="share-dd__check"
                      />
                    </button>
                  </li>
                  <li>
                    <button
                      type="button"
                      class="share-dd__item"
                      @click="setAccess('edit')"
                    >
                      <I18nText k="canvas.share.canEdit" />
                      <Check
                        v-if="access === 'edit'"
                        class="share-dd__check"
                      />
                    </button>
                  </li>
                </ul>
              </div>
            </div>
          </section>

          <section class="share-card">
            <label class="share-search">
              <Search class="share-icon share-icon--muted" />
              <input
                v-model="query"
                type="search"
                :placeholder="t('canvas.share.search')"
              />
            </label>

            <div class="share-person">
              <span
                class="share-avatar"
                :style="avatarStyle(ownerName)"
                >{{ initialOf(ownerName) }}</span
              >
              <span class="share-person__name">{{ ownerName }}</span>
              <span class="share-person__role"><I18nText k="canvas.share.owner" /></span>
            </div>

            <div
              v-for="person in collaborators"
              :key="person.id"
              class="share-person"
            >
              <span
                class="share-avatar"
                :style="avatarStyle(person.name)"
                >{{ initialOf(person.name) }}</span
              >
              <span class="share-person__name">{{ person.name }}</span>
              <div class="share-dd">
                <button
                  type="button"
                  class="share-dd__btn"
                  :disabled="saving"
                  @click="toggleMenu(`person-${person.id}`)"
                >
                  <I18nText
                    :k="person.can_edit ? 'canvas.share.canEdit' : 'canvas.share.canView'"
                  />
                  <ChevronDown class="share-chevron" />
                </button>
                <ul
                  v-if="openMenu === `person-${person.id}`"
                  class="share-dd__menu"
                >
                  <li>
                    <button
                      type="button"
                      class="share-dd__item"
                      @click="setCanEdit(person, true)"
                    >
                      <I18nText k="canvas.share.canEdit" />
                      <Check
                        v-if="person.can_edit"
                        class="share-dd__check"
                      />
                    </button>
                  </li>
                  <li>
                    <button
                      type="button"
                      class="share-dd__item"
                      @click="setCanEdit(person, false)"
                    >
                      <I18nText k="canvas.share.canView" />
                      <Check
                        v-if="!person.can_edit"
                        class="share-dd__check"
                      />
                    </button>
                  </li>
                  <li>
                    <button
                      type="button"
                      class="share-dd__item share-dd__item--danger"
                      @click="removePerson(person)"
                    >
                      <I18nText k="canvas.share.remove" />
                    </button>
                  </li>
                </ul>
              </div>
            </div>

            <button
              type="button"
              class="share-manage"
              @click="managePeople = !managePeople"
            >
              <span class="share-manage__label">
                <Settings class="share-icon" />
                <I18nText k="canvas.share.managePeople" />
              </span>
              <ChevronRight
                class="share-chevron"
                :class="{ 'share-chevron--open': managePeople }"
              />
            </button>

            <div
              v-if="managePeople || query.trim()"
              class="share-picker"
            >
              <div
                v-if="candidatesLoading"
                class="share-picker__status"
              >
                <Loader2 class="share-loading__icon" />
              </div>
              <p
                v-else-if="candidates.length === 0"
                class="share-picker__status"
              >
                <I18nText k="canvas.share.emptyCandidates" />
              </p>
              <ul
                v-else
                class="share-picker__list"
              >
                <li
                  v-for="person in candidates"
                  :key="person.id"
                >
                  <button
                    type="button"
                    class="share-candidate"
                    :class="{ 'share-candidate--on': selected.includes(person.id) }"
                    @click="toggle(person.id)"
                  >
                    <span
                      class="share-avatar"
                      :style="avatarStyle(person.name)"
                      >{{ initialOf(person.name) }}</span
                    >
                    <span class="share-person__name">{{ person.name }}</span>
                    <span
                      class="share-check"
                      :class="{ 'share-check--on': selected.includes(person.id) }"
                    >
                      <Check
                        v-if="selected.includes(person.id)"
                        class="share-check__icon"
                      />
                    </span>
                  </button>
                </li>
              </ul>
              <div class="share-picker__footer">
                <button
                  type="button"
                  class="share-copy"
                  :disabled="saving"
                  @click="send"
                >
                  <I18nText k="canvas.share.send" />
                </button>
              </div>
            </div>
          </section>

          <section class="share-send-block">
            <button
              type="button"
              class="share-send"
              @click="sendOpen = !sendOpen"
            >
              <I18nText k="canvas.share.send" />
              <ChevronDown
                class="share-chevron"
                :class="{ 'share-chevron--up': sendOpen }"
              />
            </button>
            <CanvasDiagramShareSendTab
              v-if="sendOpen"
              @done="closePanel"
            />
          </section>
        </div>
      </div>
    </div>
  </Teleport>
</template>
