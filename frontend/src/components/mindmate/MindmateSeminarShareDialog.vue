<script setup lang="ts">
/**
 * Seminar share sheet: a scrollable long-image preview, then a PNG download.
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'

import { ElDialog } from 'element-plus'

import { Download, Star, X } from '@lucide/vue'

import { useLanguage, useNotifications } from '@/composables'
import {
  ensureMarkdownRenderer,
  markdownRendererReady,
  renderRichMarkdownHtml,
} from '@/composables/core/lazyMarkdown'
import { useMindMateBranding } from '@/composables/mindmate/useMindMateBranding'
import { beijingWallClock, parseApiInstant } from '@/utils/beijingClock'
import { dataUrlToBlob, deliverExportFile } from '@/utils/deliverExportFile'
import { replaceMindmatePreviewImageUrl } from '@/utils/mindmateDiagramPreviewDisplay'
import { resolveSharePreviewBlob } from '@/utils/mindmateDiagramPreviewResolve'
import { stripTeachingDesignFlags } from '@/utils/mindmateTeachingDesignFlag'
import {
  rewriteMindmateTempImageUrls,
  sameOriginTempImageFetchUrl,
} from '@/utils/mindmateTempImageUrl'
import { seminarAvatarSurname, seminarAvatarTone } from '@/utils/seminarAvatarSurname'

export interface SeminarShareLine {
  key: string
  role: 'user' | 'assistant'
  authorName: string
  content: string
  createdAt: string
  highlighted: boolean
  /** Card / attachment label above the bubble body. */
  badge?: string
  kind?: 'text' | 'summary' | 'brief' | 'diagram' | 'image' | 'file' | 'voice'
  libraryDiagramId?: string
}

const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    lines: SeminarShareLine[]
    memberCount: number
    /** Group seminars keep the 群聊 heading. Dialogue and canvas pass the MindMate heading. */
    headingKey?: string
  }>(),
  {
    headingKey: 'mindmate.shareSheet.heading',
  }
)

const emit = defineEmits<{
  (e: 'close'): void
}>()

const { t } = useLanguage()
const notify = useNotifications()
const {
  avatarUrl: brandedAvatarUrl,
  defaultAvatar,
  displayName: brandedDisplayName,
} = useMindMateBranding('md')
const cardRef = ref<HTMLElement | null>(null)
const exporting = ref(false)
const qrSrc = ref('')
const agentAvatarSrc = ref(brandedAvatarUrl.value)

watch(brandedAvatarUrl, (url) => {
  agentAvatarSrc.value = url
})

function onAgentAvatarError(): void {
  if (agentAvatarSrc.value !== defaultAvatar) {
    agentAvatarSrc.value = defaultAvatar
  }
}

const isDialogueShare = computed(() => props.headingKey === 'mindmate.shareSheet.headingDialogue')

const exportedAt = computed(() => {
  const wall = beijingWallClock()
  return `${wall.year}-${wall.month}-${wall.day} ${wall.hour}:${wall.minute}`
})

const siteUrl = computed(() => (typeof window === 'undefined' ? '' : window.location.origin))

onMounted(() => {
  void ensureMarkdownRenderer()
})

const previewBlobUrls = ref<Record<string, string>>({})
const previewObjectUrls: string[] = []
let previewResolveId = 0
let previewReady: Promise<void> = Promise.resolve()

function pageHost(): string | undefined {
  return typeof window === 'undefined' ? undefined : window.location.host
}

function rewriteShareImageUrls(content: string): string {
  const rewritten = rewriteMindmateTempImageUrls(content, pageHost())
  return rewritten.replace(
    /(!\[[^\]]*]\()([^)\s]+)(\))/g,
    (full, open: string, src: string, close: string) => {
      if (src.includes('/temp_images/')) {
        return `${open}${sameOriginTempImageFetchUrl(src)}${close}`
      }
      return full
    }
  )
}

function applySharePreviewBlob(content: string, blobUrl: string): string {
  const replaced = replaceMindmatePreviewImageUrl(content, blobUrl)
  if (replaced !== content) {
    return replaced
  }
  if (/!\[[^\]]*]\([^)]+\)/.test(content)) {
    return content.replace(/(!\[[^\]]*]\()([^)\s]+)(\))/, `$1${blobUrl}$3`)
  }
  return `${content}\n![](${blobUrl})`.trim()
}

function shareLineMarkdown(line: SeminarShareLine): string {
  const visible = stripTeachingDesignFlags(line.content)
  const blobUrl = previewBlobUrls.value[line.key]
  const withPreview = blobUrl ? applySharePreviewBlob(visible, blobUrl) : visible
  return rewriteShareImageUrls(withPreview)
}

function revokeSharePreviews(): void {
  for (const url of previewObjectUrls) {
    URL.revokeObjectURL(url)
  }
  previewObjectUrls.length = 0
  previewBlobUrls.value = {}
}

async function resolveSharePreviews(): Promise<void> {
  const requestId = ++previewResolveId
  revokeSharePreviews()
  if (!props.open) {
    return
  }
  const next: Record<string, string> = {}
  await Promise.all(
    props.lines.map(async (line) => {
      const hasImage = /!\[[^\]]*]\([^)]+\)/.test(line.content)
      if (line.kind !== 'diagram' && line.kind !== 'image' && !hasImage && !line.libraryDiagramId) {
        return
      }
      const blob = await resolveSharePreviewBlob({
        content: line.content,
        pageHost: pageHost(),
        libraryDiagramId: line.libraryDiagramId,
      })
      if (!blob || requestId !== previewResolveId) {
        return
      }
      const url = URL.createObjectURL(blob)
      if (requestId !== previewResolveId) {
        URL.revokeObjectURL(url)
        return
      }
      previewObjectUrls.push(url)
      next[line.key] = url
    })
  )
  if (requestId !== previewResolveId) {
    return
  }
  previewBlobUrls.value = next
}

const renderedLines = computed(() => {
  void markdownRendererReady.value
  void previewBlobUrls.value
  return props.lines.map((line) => ({
    ...line,
    html: line.content ? renderRichMarkdownHtml(shareLineMarkdown(line)) : '',
  }))
})

function formatWhen(iso: string): string {
  const date = parseApiInstant(iso)
  if (!date) {
    return ''
  }
  const wall = beijingWallClock(date)
  return `${Number(wall.month)}/${Number(wall.day)} ${wall.hour}:${wall.minute}`
}

async function loadQr(): Promise<void> {
  if (!siteUrl.value) {
    return
  }
  try {
    const response = await fetch(`/api/qrcode?data=${encodeURIComponent(siteUrl.value)}&size=160`)
    if (!response.ok) {
      return
    }
    const blob = await response.blob()
    const bytes = new Uint8Array(await blob.arrayBuffer())
    let binary = ''
    for (const byte of bytes) {
      binary += String.fromCharCode(byte)
    }
    const mime = blob.type || 'image/png'
    qrSrc.value = `data:${mime};base64,${btoa(binary)}`
  } catch {
    qrSrc.value = ''
  }
}

watch(
  () => [props.open, props.lines] as const,
  ([open]) => {
    if (open) {
      void loadQr()
      previewReady = resolveSharePreviews()
      return
    }
    previewResolveId += 1
    revokeSharePreviews()
  },
  { immediate: true }
)

onUnmounted(() => {
  previewResolveId += 1
  revokeSharePreviews()
})

function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onloadend = () => {
      if (typeof reader.result === 'string') {
        resolve(reader.result)
        return
      }
      reject(new Error('Failed to read image blob'))
    }
    reader.onerror = () => reject(reader.error ?? new Error('FileReader failed'))
    reader.readAsDataURL(blob)
  })
}

async function waitForCardImages(root: HTMLElement): Promise<void> {
  const images = [...root.querySelectorAll('img')]
  await Promise.all(images.map((img) => img.decode().catch(() => undefined)))
}

async function inlineCardImages(root: HTMLElement): Promise<void> {
  const images = [...root.querySelectorAll('img')]
  await Promise.all(
    images.map(async (img) => {
      const src = img.getAttribute('src')
      if (!src || src.startsWith('data:')) {
        return
      }
      try {
        const response = await fetch(src, { credentials: 'same-origin' })
        if (!response.ok) {
          return
        }
        img.setAttribute('src', await blobToDataUrl(await response.blob()))
        await img.decode().catch(() => undefined)
      } catch {
        return
      }
    })
  )
}

async function download(): Promise<void> {
  const card = cardRef.value
  if (!card || props.lines.length === 0 || exporting.value) {
    return
  }
  exporting.value = true
  try {
    await previewReady
    await nextTick()
    await waitForCardImages(card)
    await inlineCardImages(card)
    const { toPng } = await import('html-to-image')
    const dataUrl = await toPng(card, {
      backgroundColor: '#ffffff',
      pixelRatio: 2,
    })
    const exportName =
      props.headingKey === 'mindmate.shareSheet.headingDialogue'
        ? 'mindmate-share.png'
        : 'seminar-share.png'
    await deliverExportFile(dataUrlToBlob(dataUrl), exportName)
    notify.successKey('panels.share.exportOk')
  } catch {
    notify.errorKey('panels.share.exportFail')
  } finally {
    exporting.value = false
  }
}

function close(): void {
  emit('close')
}
</script>

<template>
  <ElDialog
    :model-value="open"
    width="min(580px, 94vw)"
    append-to-body
    :show-close="false"
    :close-on-click-modal="false"
    class="mm-share-sheet mm-seminar-swiss"
    @update:model-value="(value: boolean) => !value && close()"
  >
    <template #header>
      <div class="mm-share-sheet__head">
        <h2><I18nText k="mindmate.shareSheet.title" /></h2>
        <button
          type="button"
          class="mm-share-sheet__x"
          :aria-label="t('common.close')"
          @click="close"
        >
          <X
            :size="16"
            aria-hidden="true"
          />
        </button>
      </div>
    </template>

    <div class="mm-share-sheet__scroll">
      <article
        ref="cardRef"
        class="mm-share-card"
      >
        <header class="mm-share-card__banner">
          <h3 class="mm-share-card__heading">
            <template v-if="isDialogueShare">{{ brandedDisplayName }}</template>
            <I18nText
              v-else
              :k="headingKey"
            />
          </h3>
          <p
            v-if="title"
            class="mm-share-card__sub"
          >
            {{ title }}
          </p>
        </header>
        <dl
          v-if="!isDialogueShare"
          class="mm-share-card__meta"
        >
          <div>
            <dt><I18nText k="mindmate.shareSheet.exportedAt" /></dt>
            <dd>{{ exportedAt }}</dd>
          </div>
          <div>
            <dt><I18nText k="mindmate.shareSheet.members" /></dt>
            <dd>
              <I18nText
                k="mindmate.shareSheet.memberCount"
                :params="{ n: memberCount }"
              />
            </dd>
          </div>
          <div>
            <dt><I18nText k="mindmate.shareSheet.messages" /></dt>
            <dd>
              <I18nText
                k="mindmate.shareSheet.messageCount"
                :params="{ n: lines.length }"
              />
            </dd>
          </div>
        </dl>
        <ul class="mm-share-card__list">
          <li
            v-for="line in renderedLines"
            :key="line.key"
            class="mm-share-card__line"
          >
            <span
              class="mm-share-card__avatar"
              :class="{ 'is-agent': line.role === 'assistant' }"
              :style="
                line.role === 'assistant'
                  ? undefined
                  : {
                      background: seminarAvatarTone(line.authorName).background,
                      color: seminarAvatarTone(line.authorName).color,
                    }
              "
              aria-hidden="true"
            >
              <img
                v-if="line.role === 'assistant'"
                :src="agentAvatarSrc"
                alt=""
                @error="onAgentAvatarError"
              />
              <template v-else>{{ seminarAvatarSurname(line.authorName) }}</template>
            </span>
            <div class="mm-share-card__body">
              <p class="mm-share-card__who">
                <span>{{ line.authorName }}</span>
                <time v-if="formatWhen(line.createdAt)">{{ formatWhen(line.createdAt) }}</time>
              </p>
              <div
                class="mm-share-card__bubble"
                :class="{
                  'is-summary': line.kind === 'summary',
                  'is-brief': line.kind === 'brief',
                  'is-diagram': line.kind === 'diagram',
                  'is-media':
                    line.kind === 'image' || line.kind === 'file' || line.kind === 'voice',
                }"
              >
                <p
                  v-if="line.badge"
                  class="mm-share-card__badge"
                >
                  {{ line.badge }}
                </p>
                <!-- eslint-disable vue/no-v-html -- DOMPurify in renderRichMarkdownHtml -->
                <div
                  class="mm-share-card__copy markdown-content"
                  v-html="line.html"
                />
                <!-- eslint-enable vue/no-v-html -->
              </div>
              <p
                v-if="line.highlighted"
                class="mm-share-card__star"
              >
                <Star
                  :size="12"
                  fill="currentColor"
                  aria-hidden="true"
                />
                <I18nText k="mindmate.shareSheet.highlighted" />
              </p>
            </div>
          </li>
        </ul>
        <footer class="mm-share-card__foot">
          <div class="mm-share-card__qr">
            <img
              v-if="qrSrc"
              :src="qrSrc"
              alt=""
            />
            <span v-else><I18nText k="mindmate.shareSheet.qrLabel" /></span>
          </div>
          <div class="mm-share-card__qr-copy">
            <p class="mm-share-card__qr-title"><I18nText k="mindmate.shareSheet.qrHint" /></p>
            <p class="mm-share-card__qr-brand"><I18nText k="mindmate.shareSheet.platform" /></p>
          </div>
        </footer>
      </article>
    </div>

    <template #footer>
      <div class="mm-share-sheet__actions">
        <button
          type="button"
          class="mm-share-sheet__cancel"
          @click="close"
        >
          <I18nText k="mindmate.shareSheet.cancel" />
        </button>
        <button
          type="button"
          class="mm-share-sheet__download"
          :disabled="exporting || renderedLines.length === 0"
          @click="download"
        >
          <Download
            :size="15"
            aria-hidden="true"
          />
          <I18nText k="mindmate.shareSheet.download" />
        </button>
      </div>
    </template>
  </ElDialog>
</template>

<style>
.mm-share-sheet.el-dialog {
  border-radius: 12px;
  overflow: hidden;
  padding: 0;
}

.mm-share-sheet .el-dialog__header {
  margin: 0;
  padding: 0;
}

.mm-share-sheet .el-dialog__body {
  padding: 0;
  background: #f3f4f6;
}

.mm-share-sheet .el-dialog__footer {
  padding: 12px 16px 16px;
  border-top: 1px solid #f5f5f4;
  background: #fff;
}

.mm-share-sheet__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  background: #fff;
}

.mm-share-sheet__head h2 {
  margin: 0;
  color: #18191c;
  font-size: 16px;
  font-weight: 600;
}

.mm-share-sheet__x {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border: none;
  border-radius: 999px;
  background: #f4f4f6;
  color: #6b6b76;
  cursor: pointer;
}

.mm-share-sheet__x:hover {
  background: #e7e5e4;
  color: #1c1917;
}

.mm-share-sheet__scroll {
  max-height: min(64vh, 680px);
  overflow-y: scroll;
  padding: 16px;
  background: #f3f4f6;
  scrollbar-width: thin;
  scrollbar-color: #d6d3d1 transparent;
}

.mm-share-sheet__scroll::-webkit-scrollbar {
  width: 8px;
}

.mm-share-sheet__scroll::-webkit-scrollbar-thumb {
  border-radius: 8px;
  background: #c8c8d0;
}

.mm-share-card {
  overflow: hidden;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 1px 2px rgba(24, 25, 28, 0.06);
}

.mm-share-card__banner {
  padding: 18px 16px 14px;
  background: linear-gradient(180deg, #5b4fe8 0%, #6d5efc 100%);
  color: #fff;
}

.mm-share-card__heading,
.mm-share-card__sub {
  margin: 0;
}

.mm-share-card__heading {
  font-size: 24px;
  font-weight: 700;
  line-height: 1.3;
}

.mm-share-card__sub {
  margin-top: 6px;
  font-size: 13px;
  opacity: 0.92;
}

.mm-share-card__meta {
  display: grid;
  grid-template-columns: 1.4fr 0.8fr 0.8fr;
  gap: 8px;
  margin: 0;
  padding: 12px 16px;
  background: #f3f0ff;
}

.mm-share-card__meta div {
  min-width: 0;
}

.mm-share-card__meta dt {
  color: #8b85d9;
  font-size: 11px;
}

.mm-share-card__meta dd {
  margin: 2px 0 0;
  color: #18191c;
  font-size: 13px;
  font-weight: 700;
}

.mm-share-card__list {
  list-style: none;
  margin: 0;
  padding: 14px 14px 6px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.mm-share-card__line {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.mm-share-card__avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 32px;
  height: 32px;
  overflow: hidden;
  border-radius: 50%;
  font-size: 13px;
  font-weight: 700;
}

.mm-share-card__avatar.is-agent {
  background: #f4f4f6;
}

.mm-share-card__avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.mm-share-card__body {
  min-width: 0;
  flex: 1 1 auto;
}

.mm-share-card__who {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 0 0 4px;
  color: #18191c;
  font-size: 13px;
  font-weight: 700;
}

.mm-share-card__who time {
  color: #9c9aa8;
  font-size: 11px;
  font-weight: 500;
}

.mm-share-card__bubble {
  margin: 0;
  padding: 8px 10px;
  border-radius: 10px;
  background: #f4f4f6;
  color: #18191c;
  font-size: 13px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.mm-share-card__bubble.is-summary {
  background: #f5f3ff;
  border: 1px solid #ddd6fe;
}

.mm-share-card__bubble.is-brief {
  background: #eff6ff;
  border: 1px solid #bfdbfe;
}

.mm-share-card__bubble.is-diagram {
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
}

.mm-share-card__bubble.is-media {
  background: #fafaf9;
  border: 1px dashed #d6d3d1;
}

.mm-share-card__badge {
  margin: 0 0 6px;
  color: #6d28d9;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
}

.mm-share-card__bubble.is-brief .mm-share-card__badge {
  color: #1d4ed8;
}

.mm-share-card__bubble.is-diagram .mm-share-card__badge {
  color: #047857;
}

.mm-share-card__copy {
  margin: 0;
  overflow-wrap: anywhere;
}

.mm-share-card__copy :where(p, ul, ol, pre, blockquote, h1, h2, h3, h4, table) {
  margin: 0.35em 0;
}

.mm-share-card__copy :where(p, ul, ol, pre, blockquote, h1, h2, h3, h4, table):first-child {
  margin-top: 0;
}

.mm-share-card__copy :where(p, ul, ol, pre, blockquote, h1, h2, h3, h4, table):last-child {
  margin-bottom: 0;
}

.mm-share-card__copy :where(h1, h2, h3, h4) {
  font-size: 13px;
  font-weight: 700;
  line-height: 1.4;
}

.mm-share-card__copy :where(ul, ol) {
  padding-left: 1.25em;
}

.mm-share-card__copy li {
  margin: 0.15em 0;
}

.mm-share-card__copy :where(img) {
  display: block;
  max-width: 100%;
  height: auto;
  margin: 6px 0 0;
  border-radius: 8px;
}

.mm-share-card__copy :where(code) {
  padding: 0 3px;
  border-radius: 4px;
  background: rgba(0, 0, 0, 0.06);
  font-size: 12px;
}

.mm-share-card__copy pre {
  overflow: auto;
  padding: 8px;
  border-radius: 8px;
  background: #1e1e1e;
  color: #d4d4d4;
  font-size: 12px;
  line-height: 1.45;
}

.mm-share-card__copy pre code {
  padding: 0;
  background: transparent;
  color: inherit;
}

.mm-share-card__copy blockquote {
  margin-left: 0;
  padding-left: 10px;
  border-left: 3px solid #c4b5fd;
  color: #57534e;
}

.mm-share-card__copy a {
  color: #3b6cff;
}

.mm-share-card__copy table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.mm-share-card__copy :where(th, td) {
  border: 1px solid #e7e5e4;
  padding: 4px 6px;
  text-align: left;
}

.mm-share-card__copy th {
  background: #f5f5f4;
  font-weight: 700;
}

.mm-share-card__star {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin: 6px 0 0;
  color: #f59e0b;
  font-size: 12px;
  font-weight: 600;
}

.mm-share-card__foot {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px 16px;
  border-top: 1px solid #eeeef2;
}

.mm-share-card__qr {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 84px;
  height: 84px;
  border-radius: 8px;
  background: #f4f4f6;
  color: #9c9aa8;
  font-size: 11px;
  text-align: center;
}

.mm-share-card__qr img {
  width: 76px;
  height: 76px;
  object-fit: contain;
}

.mm-share-card__qr-copy {
  min-width: 0;
}

.mm-share-card__qr-title,
.mm-share-card__qr-brand {
  margin: 0;
}

.mm-share-card__qr-title {
  color: #18191c;
  font-size: 14px;
  font-weight: 700;
}

.mm-share-card__qr-brand {
  margin-top: 6px;
  color: #9c9aa8;
  font-size: 11px;
}

.mm-share-sheet__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.mm-share-sheet__cancel,
.mm-share-sheet__download {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  /* button:has(.i18n-label) sets height:auto and outranks a plain height. */
  min-height: 36px;
  padding: 6px 16px;
  border: 1px solid transparent;
  border-radius: 9999px;
  font: inherit;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.2;
  cursor: pointer;
}

.mm-share-sheet__cancel {
  background: #f3f4f6;
  border-color: #e7e5e4;
  color: #18191c;
}

.mm-share-sheet__cancel:hover {
  background: #e7e5e4;
  color: #1c1917;
}

.mm-share-sheet__download {
  background: #3b6cff;
  border-color: #3b6cff;
  color: #fff;
}

.mm-share-sheet__download:hover:not(:disabled) {
  background: #2f57e0;
  border-color: #2f57e0;
}

.mm-share-sheet__download:disabled {
  opacity: 0.6;
  cursor: default;
}
</style>
