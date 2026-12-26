import { createPinia, setActivePinia } from 'pinia'

import { describe, expect, it } from 'vitest'

import { useMindMateStore } from '@/stores/mindmate'

describe('useMindMateStore conversation route', () => {
  it('keeps library-open routing when the conversation list is empty', () => {
    setActivePinia(createPinia())
    const store = useMindMateStore()

    store.rememberConversationRoute('conv-1', {
      difyUser: 'mindbot-user',
      server: 2,
      mindbotConfigId: 9,
    })

    expect(store.getConversationRoute('conv-1')).toEqual({
      difyUser: 'mindbot-user',
      server: 2,
      mindbotConfigId: 9,
    })
  })

  it('clears remembered routing on reset', () => {
    setActivePinia(createPinia())
    const store = useMindMateStore()
    store.rememberConversationRoute('conv-1', { difyUser: 'mindbot-user', server: 2 })
    store.reset()
    expect(store.getConversationRoute('conv-1')).toEqual({
      difyUser: undefined,
      server: undefined,
      mindbotConfigId: undefined,
    })
  })
})
