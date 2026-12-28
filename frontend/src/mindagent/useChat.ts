import { computed, onScopeDispose, reactive, ref } from 'vue'

import { useUIStore } from '@/stores/ui'

import {
  type ChatMessage,
  type Thread,
  createThread,
  errorText,
  getMessages,
  limits,
  sendTurn,
} from './chatApi'
import { useChatLabels } from './chatLabels'

export function useChat() {
  const ui = useUIStore()
  const labels = useChatLabels()
  const active = ref<Thread | null>(null)
  const messages = ref<ChatMessage[]>([])
  const draft = ref('')
  const subject = ref('')
  const diagram = ref(false)
  const recall = ref(true)
  const reloadKey = ref(0)
  const streaming = ref(false)
  const loading = ref(false)
  const notice = ref('')
  const canSend = computed(
    () =>
      !loading.value &&
      !streaming.value &&
      !!draft.value.trim() &&
      draft.value.length <= limits.message &&
      subject.value.length <= limits.subject
  )
  let operation: AbortController | undefined
  let sequence = 0

  onScopeDispose(() => operation?.abort())

  function reset(thread: Thread | null = null, history: ChatMessage[] = []) {
    operation?.abort()
    operation = undefined
    active.value = thread
    subject.value = thread?.subject ?? ''
    draft.value = ''
    diagram.value = false
    messages.value = history
    streaming.value = false
    loading.value = false
    notice.value = ''
  }

  async function open(thread: Thread) {
    if (streaming.value) return
    operation?.abort()
    operation = new AbortController()
    const { signal } = operation
    loading.value = true
    notice.value = ''
    try {
      const history = await getMessages(thread.id, signal)
      if (!signal.aborted) reset(thread, history)
    } catch (error) {
      if (!signal.aborted) notice.value = errorText(error, labels.value.failed)
    } finally {
      if (!signal.aborted) loading.value = false
    }
  }

  function stop() {
    if (!streaming.value) return
    operation?.abort()
    streaming.value = false
    notice.value = labels.value.stopped
    const last = messages.value[messages.value.length - 1]
    if (last?.role === 'assistant' && !last.content) messages.value.pop()
  }

  async function send() {
    if (!canSend.value) return
    const message = draft.value.trim()
    const language = ui.promptLanguage
    const turn = {
      message,
      language,
      ...(diagram.value && { diagram: true as const }),
      ...(!recall.value && { use_memory: false }),
    }
    operation = new AbortController()
    const { signal } = operation
    streaming.value = true
    notice.value = ''
    const reply = reactive<ChatMessage>({
      id: `reply-${++sequence}`,
      role: 'assistant',
      content: '',
    })
    try {
      if (!active.value) {
        const title = Array.from(message).slice(0, limits.title).join('')
        const thread = await createThread(title, subject.value.trim(), signal)
        if (signal.aborted) return
        active.value = thread
        subject.value = thread.subject
      }
      draft.value = ''
      messages.value.push({ id: `ask-${sequence}`, role: 'user', content: message }, reply)
      await sendTurn(active.value.id, turn, signal, (event) => {
        if (signal.aborted) return
        if (event.event === 'delta') reply.content += event.text
        else reloadKey.value++
      })
    } catch (error) {
      if (signal.aborted) return
      notice.value = errorText(error, labels.value.failed)
      if (!reply.content && !draft.value) draft.value = message
    } finally {
      if (!signal.aborted) {
        if (!reply.content && messages.value[messages.value.length - 1] === reply)
          messages.value.pop()
        streaming.value = false
      }
    }
  }

  return {
    recall,
    active,
    messages,
    draft,
    subject,
    diagram,
    reloadKey,
    streaming,
    loading,
    notice,
    canSend,
    open,
    reset,
    send,
    stop,
  }
}
