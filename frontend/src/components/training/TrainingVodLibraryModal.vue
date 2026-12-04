<script setup lang="ts">
/**
 * Video library: folders, the clips inside, and an upload into the open folder.
 */
import { computed, ref, watch } from 'vue'

import { Check, Clapperboard, Ellipsis, Folder, Video, X } from '@lucide/vue'

import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage } from '@/composables'
import { uploadVodFile } from '@/composables/admin/uploadVodFile'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type TrainingVodFolder,
  type TrainingVodItem,
  createTrainingVodFolder,
  deleteTrainingVodFolder,
  deleteTrainingVodMedia,
  fetchTrainingVodLibrary,
  registerTrainingVodMedia,
  renameTrainingVodFolder,
  renameTrainingVodMedia,
  signTrainingVodUpload,
} from '@/utils/trainingVodApi'

const UNFILED = 'none'

const props = defineProps<{
  open: boolean
  mediaId: string
  autoplay: boolean
}>()

const emit = defineEmits<{
  close: []
  apply: [value: { id: string | null; autoplay: boolean }]
}>()

const { t } = useLanguage()
const notify = useNotifications()
const folders = ref<TrainingVodFolder[]>([])
const items = ref<TrainingVodItem[]>([])
const opened = ref('')
const picked = ref('')
const playOnOpen = ref(false)
const query = ref('')
const failed = ref(false)
const naming = ref(false)
const folderName = ref('')
const busy = ref(false)
const percent = ref(0)
const menuKey = ref('')
const renameKey = ref('')
const renameDraft = ref('')

const visible = computed({
  get: () => props.open,
  set: (value: boolean) => {
    if (!value) emit('close')
  },
})
const openedFolder = computed(
  () => folders.value.find((folder) => folder.id === opened.value) ?? null
)
const openedTitle = computed(() => {
  if (opened.value === UNFILED) return t('training.builder.vodUnfiled')
  return openedFolder.value?.name || ''
})
const visibleFolders = computed(() => {
  const needle = query.value.trim().toLowerCase()
  if (!needle) return folders.value
  return folders.value.filter((folder) => folder.name.toLowerCase().includes(needle))
})
const visibleItems = computed(() => {
  const needle = query.value.trim().toLowerCase()
  return items.value.filter((item) => {
    const inFolder = opened.value === UNFILED ? !item.folder_id : item.folder_id === opened.value
    if (!inFolder) return false
    if (!needle) return true
    return item.title.toLowerCase().includes(needle)
  })
})

function showCurrentFolder(): void {
  const current = items.value.find((item) => item.id === picked.value)
  if (current?.folder_id) opened.value = current.folder_id
  else if (picked.value) opened.value = UNFILED
}

async function reload(): Promise<void> {
  failed.value = false
  try {
    const library = await fetchTrainingVodLibrary()
    folders.value = library.folders
    items.value = library.items
  } catch {
    failed.value = true
  }
}

function onAddFolder(): void {
  if (!naming.value) {
    naming.value = true
    return
  }
  void commitFolder()
}

watch(
  () => props.open,
  (on) => {
    if (!on) return
    opened.value = ''
    picked.value = props.mediaId || ''
    playOnOpen.value = Boolean(props.autoplay && picked.value)
    query.value = ''
    naming.value = false
    folderName.value = ''
    percent.value = 0
    menuKey.value = ''
    renameKey.value = ''
    void reload().then(() => {
      if (props.open) showCurrentFolder()
    })
  }
)

function onQuery(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  query.value = target.value
}

function onFolderName(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  folderName.value = target.value
}

function openFolder(id: string): void {
  naming.value = false
  opened.value = id
  query.value = ''
}

function closeFolder(): void {
  opened.value = ''
  query.value = ''
}

function choose(id: string): void {
  picked.value = id
  if (!id) playOnOpen.value = false
}

function onAutoplay(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  playOnOpen.value = target.checked
}

function statusKey(status: string): string {
  if (status === 'failed') return 'admin.vod.statusFailed'
  if (status === 'pending') return 'admin.vod.statusPending'
  return 'admin.vod.statusProcessing'
}

function durationLabel(ms: number | null): string {
  if (!ms || ms < 0) return ''
  const total = Math.round(ms / 1000)
  const minutes = Math.floor(total / 60)
  const seconds = String(total % 60).padStart(2, '0')
  return `${minutes}:${seconds}`
}

async function commitFolder(): Promise<void> {
  const name = folderName.value.trim()
  if (!name || busy.value) return
  busy.value = true
  try {
    const created = await createTrainingVodFolder(name)
    naming.value = false
    folderName.value = ''
    await reload()
    opened.value = created.id
  } catch {
    notify.errorKey('training.builder.vodFolderFailed')
  } finally {
    busy.value = false
  }
}

async function onFile(event: Event): Promise<void> {
  const input = event.target
  if (!(input instanceof HTMLInputElement)) return
  const file = input.files?.[0]
  input.value = ''
  if (!file || busy.value || !opened.value) return
  const folderId = opened.value === UNFILED ? null : opened.value
  busy.value = true
  percent.value = 0
  try {
    const title = file.name.replace(/\.[^.]+$/, '') || file.name
    const created = await uploadVodFile({
      file,
      title,
      folderId,
      onProgress: (progress) => {
        percent.value = Math.round(progress.percent * 100)
      },
      signUpload: () => signTrainingVodUpload(folderId),
      registerMedia: (payload) =>
        registerTrainingVodMedia({
          fileId: payload.fileId,
          title: payload.title,
          folderId,
          sourceContext: payload.sourceContext,
        }),
    })
    await reload()
    const row = items.value.find((item) => item.id === created.id)
    if (row?.status === 'ready') picked.value = row.id
  } catch {
    notify.errorKey('training.builder.vodUploadFailed')
  } finally {
    busy.value = false
    percent.value = 0
  }
}

function clearMenu(): void {
  menuKey.value = ''
}

function onMore(key: string, event: Event): void {
  event.stopPropagation()
  menuKey.value = menuKey.value === key ? '' : key
}

function onRenameDraft(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  renameDraft.value = target.value
}

function beginRename(key: string, name: string): void {
  menuKey.value = ''
  renameKey.value = key
  renameDraft.value = name
}

function cancelRename(): void {
  renameKey.value = ''
  renameDraft.value = ''
}

async function commitRename(): Promise<void> {
  const key = renameKey.value
  const name = renameDraft.value.trim()
  if (!key || busy.value) return
  renameKey.value = ''
  if (!name) return
  const split = key.indexOf(':')
  const kind = key.slice(0, split)
  const id = key.slice(split + 1)
  busy.value = true
  try {
    if (kind === 'folder') await renameTrainingVodFolder(id, name)
    else await renameTrainingVodMedia(id, name)
    await reload()
  } catch {
    notify.errorKey('training.builder.vodChangeFailed')
  } finally {
    busy.value = false
  }
}

async function removeFolder(id: string): Promise<void> {
  menuKey.value = ''
  try {
    await swissGlassConfirm(
      String(t('admin.vod.folderDeleteConfirm')),
      String(t('admin.vod.folderDelete')),
      { type: 'warning' }
    )
  } catch {
    return
  }
  busy.value = true
  try {
    await deleteTrainingVodFolder(id)
    await reload()
  } catch {
    notify.errorKey('training.builder.vodChangeFailed')
  } finally {
    busy.value = false
  }
}

async function removeVideo(id: string): Promise<void> {
  menuKey.value = ''
  try {
    await swissGlassConfirm(String(t('admin.vod.deleteConfirm')), String(t('admin.vod.delete')), {
      type: 'warning',
    })
  } catch {
    return
  }
  busy.value = true
  try {
    await deleteTrainingVodMedia(id)
    if (picked.value === id) choose('')
    await reload()
  } catch {
    notify.errorKey('training.builder.vodChangeFailed')
  } finally {
    busy.value = false
  }
}

function apply(): void {
  const id = picked.value || null
  emit('apply', { id, autoplay: Boolean(id && playOnOpen.value) })
}
</script>

<template>
  <SwissGlassDialog
    v-model="visible"
    :ribbon="t('training.builder.ribbonMedia')"
    ribbon-key="training.builder.ribbonMedia"
    :title="t('training.builder.vodLibrary')"
    title-key="training.builder.vodLibrary"
    :line1="t('training.builder.vodHint')"
    line1-key="training.builder.vodHint"
    :icon="Video"
    width="min(40rem, 94vw)"
  >
    <div
      class="vod-lib swiss-glass-stack"
      @click="clearMenu"
    >
      <div
        v-if="opened"
        class="vod-lib__crumb"
      >
        <button
          type="button"
          @click="closeFolder"
        >
          <I18nText k="training.builder.vodLibrary" />
        </button>
        <span>/</span>
        <span>{{ openedTitle }}</span>
      </div>
      <input
        class="vod-lib__search"
        type="search"
        :value="query"
        :placeholder="t('training.builder.vodSearch')"
        :aria-label="t('training.builder.vodSearch')"
        @input="onQuery"
      />
      <div
        v-if="!opened"
        class="vod-lib__grid"
      >
        <div
          v-for="folder in visibleFolders"
          :key="folder.id"
          class="vod-lib__tile"
          :class="{ 'is-menu': menuKey === `folder:${folder.id}` }"
        >
          <button
            type="button"
            class="vod-lib__hit"
            @click="openFolder(folder.id)"
          >
            <span class="vod-lib__glyph">
              <Folder
                :size="32"
                :stroke-width="1.5"
              />
            </span>
            <span
              v-if="renameKey !== `folder:${folder.id}`"
              class="vod-lib__name"
              >{{ folder.name }}</span
            >
          </button>
          <input
            v-if="renameKey === `folder:${folder.id}`"
            class="vod-lib__rename"
            type="text"
            maxlength="80"
            :value="renameDraft"
            :aria-label="t('settings.knowledge.rename')"
            @click.stop
            @input="onRenameDraft"
            @keydown.enter.prevent="commitRename"
            @keydown.esc.prevent="cancelRename"
            @blur="commitRename"
          />
          <button
            type="button"
            class="vod-lib__more"
            :aria-label="t('training.builder.vodMore')"
            @click="onMore(`folder:${folder.id}`, $event)"
          >
            <Ellipsis
              :size="14"
              aria-hidden="true"
            />
          </button>
          <div
            v-if="menuKey === `folder:${folder.id}`"
            class="vod-lib__menu"
            @click.stop
          >
            <button
              type="button"
              @click="beginRename(`folder:${folder.id}`, folder.name)"
            >
              <I18nText k="settings.knowledge.rename" />
            </button>
            <button
              type="button"
              @click="removeFolder(folder.id)"
            >
              <I18nText k="admin.vod.delete" />
            </button>
          </div>
        </div>
        <div class="vod-lib__tile">
          <button
            type="button"
            class="vod-lib__hit"
            @click="openFolder(UNFILED)"
          >
            <span class="vod-lib__glyph">
              <Folder
                :size="32"
                :stroke-width="1.5"
              />
            </span>
            <span class="vod-lib__name"><I18nText k="training.builder.vodUnfiled" /></span>
          </button>
        </div>
      </div>
      <div
        v-else
        class="vod-lib__grid"
      >
        <div
          v-for="item in visibleItems"
          :key="item.id"
          class="vod-lib__tile"
          :class="{ 'is-on': picked === item.id, 'is-menu': menuKey === `video:${item.id}` }"
        >
          <button
            type="button"
            class="vod-lib__hit"
            :disabled="item.status !== 'ready'"
            @click="choose(item.id)"
          >
            <span class="vod-lib__glyph">
              <Clapperboard
                :size="28"
                :stroke-width="1.5"
              />
            </span>
            <span
              v-if="renameKey !== `video:${item.id}`"
              class="vod-lib__name"
              >{{ item.title }}</span
            >
            <span class="vod-lib__meta">
              <template v-if="item.status === 'ready'">{{
                durationLabel(item.duration_ms)
              }}</template>
              <I18nText
                v-else
                :k="statusKey(item.status)"
              />
            </span>
          </button>
          <input
            v-if="renameKey === `video:${item.id}`"
            class="vod-lib__rename"
            type="text"
            maxlength="200"
            :value="renameDraft"
            :aria-label="t('settings.knowledge.rename')"
            @click.stop
            @input="onRenameDraft"
            @keydown.enter.prevent="commitRename"
            @keydown.esc.prevent="cancelRename"
            @blur="commitRename"
          />
          <button
            type="button"
            class="vod-lib__more"
            :aria-label="t('training.builder.vodMore')"
            @click="onMore(`video:${item.id}`, $event)"
          >
            <Ellipsis
              :size="14"
              aria-hidden="true"
            />
          </button>
          <div
            v-if="menuKey === `video:${item.id}`"
            class="vod-lib__menu"
            @click.stop
          >
            <button
              type="button"
              @click="beginRename(`video:${item.id}`, item.title)"
            >
              <I18nText k="settings.knowledge.rename" />
            </button>
            <button
              type="button"
              @click="removeVideo(item.id)"
            >
              <I18nText k="admin.vod.delete" />
            </button>
          </div>
        </div>
        <p
          v-if="!failed && visibleItems.length === 0"
          class="vod-lib__empty"
        >
          <I18nText k="training.builder.vodEmpty" />
        </p>
      </div>
      <p
        v-if="failed"
        class="swiss-glass-error"
      >
        <I18nText k="training.builder.vodLoadFailed" />
      </p>
      <p
        v-if="busy && percent"
        class="vod-lib__empty"
      >
        <I18nText k="training.builder.vodUploading" />
        {{ percent }}%
      </p>
      <div class="vod-lib__dock">
        <template v-if="!opened">
          <input
            v-if="naming"
            class="vod-lib__name-input"
            type="text"
            maxlength="80"
            :value="folderName"
            :placeholder="t('training.builder.vodFolderName')"
            :aria-label="t('training.builder.vodFolderName')"
            :disabled="busy"
            @input="onFolderName"
            @keydown.enter.prevent="commitFolder"
          />
          <button
            type="button"
            class="vod-lib__dock-btn"
            :disabled="busy"
            @click="onAddFolder"
          >
            <I18nText k="training.builder.vodAddFolder" />
          </button>
        </template>
        <label
          v-else
          class="vod-lib__dock-btn"
        >
          <I18nText k="training.builder.vodUpload" />
          <input
            type="file"
            accept="video/*"
            :disabled="busy"
            @change="onFile"
          />
        </label>
        <button
          type="button"
          class="vod-lib__dock-btn"
          @click="choose('')"
        >
          <I18nText k="training.builder.vodNone" />
        </button>
      </div>
      <label class="vod-lib__auto">
        <input
          type="checkbox"
          :checked="playOnOpen"
          :disabled="!picked"
          @change="onAutoplay"
        />
        <span><I18nText k="training.builder.vodAutoplay" /></span>
      </label>
    </div>
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
          @click="emit('close')"
        >
          <X
            :size="15"
            aria-hidden="true"
          />
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          :disabled="busy"
          @click="apply"
        >
          <Check
            :size="15"
            aria-hidden="true"
          />
          <I18nText k="training.builder.glassDone" />
        </button>
      </div>
    </template>
  </SwissGlassDialog>
</template>

<style scoped src="./trainingVodLibraryModal.css"></style>
