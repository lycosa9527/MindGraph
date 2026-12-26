<script setup lang="ts">
import {
  BookMarked,
  Download,
  FolderOpen,
  GitFork,
  LoaderCircle,
  PanelsTopLeft,
  Plus,
  Presentation,
  X,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

import TeachingPagePreview from './TeachingPagePreview.vue'
import type { WorkspaceSession } from './workspaceSessions'
import { revisionTitle } from './workspaceState'

const props = defineProps<{
  session: WorkspaceSession
  canPublish: boolean
}>()
const emit = defineEmits<{
  output: [index: number]
  attach: []
  close: []
}>()
const { t } = useLanguage()
const { state, busy, pane, playback, pageHtml, player, publish } = props.session
const panes = { resources: FolderOpen, outputs: PanelsTopLeft, preview: Presentation }
</script>

<template>
  <section class="inspector">
    <div class="inspector-bar">
      <nav>
        <button
          v-for="(icon, tab) in panes"
          :key="tab"
          :aria-pressed="pane === tab"
          @click="pane = tab"
        >
          <component
            :is="icon"
            :size="15"
          /><I18nText :k="`canvas.web.${tab}`" />
        </button>
      </nav>
      <button
        type="button"
        class="close-preview preview-exit"
        :aria-label="t('canvas.web.closePreview')"
        :title="t('canvas.web.closePreview')"
        @click="emit('close')"
      >
        <X :size="16" />
      </button>
    </div>
    <div
      v-if="pane === 'resources'"
      class="listing"
    >
      <details
        v-if="state.source"
        open
      >
        <summary>{{ state.source.title }}</summary>
        <p>{{ state.source.outline }}</p>
      </details>
      <p v-else>{{ state.topic || state.prompt }}</p>
      <div
        v-for="item in state.resources"
        :key="item.id"
      >
        <label
          ><input
            v-model="state.selection.files"
            :disabled="!!busy"
            type="checkbox"
            :value="item.id"
          />
          {{ item.name }}</label
        >
        <p>{{ item.text }}</p>
      </div>
      <button
        :disabled="!!busy"
        @click="emit('attach')"
      >
        <Plus :size="16" /><I18nText k="canvas.web.textFiles" />
      </button>
    </div>
    <div
      v-else-if="pane === 'outputs'"
      class="listing"
    >
      <button
        v-if="state.source"
        :disabled="!!busy"
        @click="emit('output', -1)"
      >
        <GitFork :size="16" /><I18nText k="canvas.web.draft" />
      </button>
      <button
        v-for="(version, i) in state.revisions"
        :key="i"
        :disabled="!!busy"
        :aria-current="i === state.active"
        @click="emit('output', i)"
      >
        <PanelsTopLeft :size="16" /><span
          >{{ revisionTitle(version) }}.html<small
            ><I18nText
              v-if="version.deck"
              k="canvas.web.version"
              :params="{ n: i + 1, count: version.deck.slides.length + 1 }" /><I18nText
              v-else
              k="canvas.web.pageVersion"
              :params="{ n: i + 1 }" /></small
        ></span>
      </button>
    </div>
    <template v-else-if="pageHtml || player">
      <TeachingPagePreview
        :page-html="pageHtml"
        :player="player"
        :playback="playback"
        :source="!!state.source"
        @playback="playback = $event"
      />
      <div class="actions">
        <button
          :disabled="!!busy"
          @click="publish('download')"
        >
          <LoaderCircle
            v-if="busy === 'download'"
            class="spin"
            :size="16"
          /><Download
            v-else
            :size="16"
          /><I18nText k="canvas.web.download" />
        </button>
        <button
          v-if="props.canPublish"
          class="primary"
          :disabled="!!busy"
          @click="publish('publish')"
        >
          <LoaderCircle
            v-if="busy === 'publish'"
            class="spin"
            :size="16"
          /><BookMarked
            v-else
            :size="16"
          /><I18nText k="canvas.web.save" />
        </button>
      </div>
    </template>
    <div
      v-else
      class="waiting"
      role="status"
    >
      <LoaderCircle
        class="spin"
        :size="24"
      /><I18nText k="canvas.web.building" />
    </div>
  </section>
</template>

<style scoped src="./studio.css"></style>
