<script setup lang="ts">
/**
 * Student actions for a live class.
 * Danmu and emoji fly across the top of every screen.
 * Hands, questions, and comments sit in a chat at the bottom left.
 * On the phone remote that chat stays a pill at the top right.
 */
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import {
  Captions,
  ChevronDown,
  FaceSlightlySmiling,
  Hand,
  MessageCircleQuestionMark,
} from '@lucide/vue'

import { useLanguage } from '@/composables'
import {
  ROOM_EMOJIS,
  type RoomKind,
  dismissDanmu,
  flyingDanmu,
  roomHands,
  roomMessages,
  roomSessionId,
} from '@/composables/training/trainingRoom'
import { useTrainingRoom } from '@/composables/training/useTrainingRoom'
import { isTrainingRemotePath } from '@/utils/trainingClient'

const { t } = useLanguage()
const route = useRoute()
const { open, canAct, canComment, myHandUp, sending, send } = useTrainingRoom()

const collapsed = ref(true)
const unread = ref(0)
const panel = ref<'question' | 'danmu' | 'emoji' | null>(null)
const question = ref('')
const danmu = ref('')
const comment = ref('')
const listEl = ref<HTMLElement | null>(null)
const questionInput = ref<HTMLInputElement | null>(null)
const danmuInput = ref<HTMLInputElement | null>(null)
const liveDanmu = ref('')
const composing = ref(false)
const onRemote = computed(() => isTrainingRemotePath(route.path))

const handCount = computed(() => roomHands.value.length)

watch(
  () => roomMessages.value[roomMessages.value.length - 1]?.id ?? 0,
  (id, prev) => {
    if (!open.value || !collapsed.value || id <= 0 || id <= (prev ?? 0)) return
    const last = roomMessages.value[roomMessages.value.length - 1]
    if (!last) return
    const oneLine = (prev ?? 0) > 0 || roomMessages.value.length === 1
    if (!oneLine) return
    if (last.kind === 'hand' || last.kind === 'question') {
      if (onRemote.value) {
        if (last.kind === 'question') unread.value += 1
        return
      }
      void reveal()
      return
    }
    unread.value += 1
  }
)

watch(roomSessionId, () => {
  panel.value = null
  question.value = ''
  danmu.value = ''
  comment.value = ''
  unread.value = 0
  collapsed.value = true
})

watch(open, (isOpen) => {
  if (!isOpen) panel.value = null
})

watch(panel, (name, _prev, onCleanup) => {
  if (!name) return
  function onEscape(event: KeyboardEvent): void {
    if (event.key === 'Escape') panel.value = null
  }
  document.addEventListener('keydown', onEscape)
  onCleanup(() => document.removeEventListener('keydown', onEscape))
  if (name !== 'question' && name !== 'danmu') return
  void nextTick(() => {
    const input = name === 'question' ? questionInput.value : danmuInput.value
    input?.focus()
  })
})

watch(
  () => flyingDanmu.value[flyingDanmu.value.length - 1]?.id ?? 0,
  () => {
    const last = flyingDanmu.value[flyingDanmu.value.length - 1]
    liveDanmu.value = last ? `${last.name} ${last.text}` : ''
  }
)

watch(
  () => (collapsed.value ? 0 : roomMessages.value.length),
  async (count) => {
    if (!count) return
    await nextTick()
    const el = listEl.value
    if (!el) return
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 48
    if (nearBottom) el.scrollTop = el.scrollHeight
  }
)

function togglePanel(next: 'question' | 'danmu' | 'emoji'): void {
  panel.value = panel.value === next ? null : next
}

async function reveal(): Promise<void> {
  collapsed.value = false
  unread.value = 0
  await nextTick()
  if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
}

function onComposeStart(): void {
  composing.value = true
}

function onComposeEnd(): void {
  window.setTimeout(() => {
    composing.value = false
  }, 0)
}

function blockCompose(event: KeyboardEvent): void {
  if (composing.value || event.isComposing) event.preventDefault()
}

function onDanmuEnd(event: AnimationEvent, id: number): void {
  if (event.target !== event.currentTarget) return
  dismissDanmu(id)
}

async function toggleHand(): Promise<void> {
  await send(myHandUp.value ? 'hand_down' : 'hand')
}

async function submit(kind: RoomKind, text: string): Promise<void> {
  const sent = await send(kind, text)
  if (!sent) return
  if (kind === 'question') {
    question.value = ''
    panel.value = null
  } else if (kind === 'danmu') {
    danmu.value = ''
    panel.value = null
  } else if (kind === 'emoji') {
    panel.value = null
  } else if (kind === 'comment') {
    comment.value = ''
  }
}
</script>

<template>
  <p
    v-if="open && liveDanmu"
    class="room-live"
    aria-live="polite"
  >
    {{ liveDanmu }}
  </p>
  <div
    v-if="open"
    class="room-sky"
    aria-hidden="true"
  >
    <span
      v-for="item in flyingDanmu"
      :key="item.id"
      class="room-danmu"
      :class="{ 'room-danmu--emoji': item.emoji }"
      :style="{ top: `${8 + item.lane * 40}px` }"
      @animationend="onDanmuEnd($event, item.id)"
    >
      <span class="room-danmu__name">{{ item.name }}</span>
      <span class="room-danmu__text">{{ item.text }}</span>
    </span>
  </div>

  <button
    v-if="open && panel"
    class="room-back"
    type="button"
    tabindex="-1"
    aria-hidden="true"
    @click="panel = null"
  />

  <section
    v-if="open"
    class="room-chat"
    :class="{
      'room-chat--collapsed': collapsed,
      'room-chat--remote': onRemote,
    }"
    :aria-label="t('training.room.chat')"
  >
    <header class="room-chat__bar">
      <button
        class="room-chat__title"
        type="button"
        @click="collapsed ? reveal() : (collapsed = true)"
      >
        <I18nText
          k="training.room.chat"
          dense
        />
        <span
          v-if="handCount"
          class="room-chat__count"
        >
          <I18nText
            k="training.room.hands"
            :params="{ n: handCount }"
            dense
          />
        </span>
        <span
          v-if="collapsed && unread"
          class="room-chat__unread"
          >{{ unread }}</span
        >
      </button>
      <button
        class="room-chat__fold"
        type="button"
        :aria-label="t(collapsed ? 'training.room.expand' : 'training.room.collapse')"
        @click="collapsed ? reveal() : (collapsed = true)"
      >
        <ChevronDown
          :size="16"
          :class="{ 'is-open': !collapsed }"
        />
      </button>
    </header>

    <div
      v-if="!collapsed && handCount"
      class="room-chat__hands"
    >
      <span
        v-for="hand in roomHands"
        :key="hand.user_id"
        class="room-chat__chip"
        >✋ {{ hand.name }}</span
      >
    </div>

    <div
      v-if="!collapsed"
      ref="listEl"
      class="room-chat__log"
      role="log"
      aria-live="polite"
    >
      <p
        v-if="!roomMessages.length"
        class="room-chat__empty"
      >
        <I18nText
          k="training.room.empty"
          dense
        />
      </p>
      <article
        v-for="row in roomMessages"
        :key="row.id"
        class="room-chat__row"
        :class="`room-chat__row--${row.kind}`"
      >
        <p class="room-chat__who">
          <span class="room-chat__name">{{ row.name }}</span>
          <span
            v-if="row.kind === 'question'"
            class="room-badge"
          >
            <I18nText
              k="training.room.questionBadge"
              dense
            />
          </span>
        </p>
        <p
          v-if="row.kind === 'hand'"
          class="room-chat__body"
        >
          <I18nText
            k="training.room.raised"
            dense
          />
        </p>
        <p
          v-else-if="row.kind === 'hand_down'"
          class="room-chat__body"
        >
          <I18nText
            k="training.room.lowered"
            dense
          />
        </p>
        <p
          v-else
          class="room-chat__body"
        >
          {{ row.text }}
        </p>
      </article>
    </div>

    <form
      v-if="!collapsed && canComment"
      class="room-chat__form"
      @submit.prevent="submit('comment', comment)"
    >
      <input
        v-model="comment"
        class="room-chat__input"
        type="text"
        maxlength="200"
        autocomplete="off"
        :placeholder="t('training.room.commentPlaceholder')"
        :aria-label="t('training.room.commentPlaceholder')"
        @compositionstart="onComposeStart"
        @compositionend="onComposeEnd"
        @keydown.enter="blockCompose"
      />
      <button
        class="room-chat__send"
        type="submit"
        :disabled="sending || !comment.trim()"
      >
        <I18nText
          k="training.room.send"
          dense
        />
      </button>
    </form>
  </section>

  <div
    v-if="open && canAct"
    class="room-dock"
  >
    <form
      v-if="panel === 'question'"
      class="room-pop"
      @submit.prevent="submit('question', question)"
    >
      <input
        ref="questionInput"
        v-model="question"
        class="room-pop__input"
        type="text"
        maxlength="200"
        autocomplete="off"
        :placeholder="t('training.room.questionPlaceholder')"
        :aria-label="t('training.room.questionPlaceholder')"
        @compositionstart="onComposeStart"
        @compositionend="onComposeEnd"
        @keydown.enter="blockCompose"
      />
      <button
        class="room-pop__send"
        type="submit"
        :disabled="sending || !question.trim()"
      >
        <I18nText
          k="training.room.send"
          dense
        />
      </button>
    </form>
    <form
      v-else-if="panel === 'danmu'"
      class="room-pop"
      @submit.prevent="submit('danmu', danmu)"
    >
      <input
        ref="danmuInput"
        v-model="danmu"
        class="room-pop__input"
        type="text"
        maxlength="30"
        autocomplete="off"
        :placeholder="t('training.room.danmuPlaceholder')"
        :aria-label="t('training.room.danmuPlaceholder')"
        @compositionstart="onComposeStart"
        @compositionend="onComposeEnd"
        @keydown.enter="blockCompose"
      />
      <button
        class="room-pop__send"
        type="submit"
        :disabled="sending || !danmu.trim()"
      >
        <I18nText
          k="training.room.send"
          dense
        />
      </button>
    </form>
    <div
      v-else-if="panel === 'emoji'"
      class="room-pop room-emoji"
      role="group"
      :aria-label="t('training.room.emoji')"
    >
      <button
        v-for="emoji in ROOM_EMOJIS"
        :key="emoji"
        type="button"
        :disabled="sending"
        :aria-label="emoji"
        @click="submit('emoji', emoji)"
      >
        {{ emoji }}
      </button>
    </div>

    <div class="room-dock__bar">
      <button
        class="room-dock__btn"
        :class="{ 'is-up': myHandUp }"
        type="button"
        :aria-pressed="myHandUp"
        @click="toggleHand"
      >
        <Hand :size="18" />
        <I18nText
          :k="myHandUp ? 'training.room.handDown' : 'training.room.hand'"
          dense
        />
      </button>
      <button
        class="room-dock__btn"
        :class="{ 'is-on': panel === 'question' }"
        type="button"
        :aria-pressed="panel === 'question'"
        @click="togglePanel('question')"
      >
        <MessageCircleQuestionMark :size="18" />
        <I18nText
          k="training.room.question"
          dense
        />
      </button>
      <button
        class="room-dock__btn"
        :class="{ 'is-on': panel === 'danmu' }"
        type="button"
        :aria-pressed="panel === 'danmu'"
        @click="togglePanel('danmu')"
      >
        <Captions :size="18" />
        <I18nText
          k="training.room.danmu"
          dense
        />
      </button>
      <button
        class="room-dock__btn"
        :class="{ 'is-on': panel === 'emoji' }"
        type="button"
        :aria-pressed="panel === 'emoji'"
        :aria-label="t('training.room.emoji')"
        @click="togglePanel('emoji')"
      >
        <FaceSlightlySmiling :size="18" />
      </button>
    </div>
  </div>
</template>

<style scoped src="./trainingRoom.css"></style>
