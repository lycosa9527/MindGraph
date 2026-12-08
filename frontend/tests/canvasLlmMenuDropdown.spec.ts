import { createApp, nextTick } from 'vue'

import { createPinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import CanvasLlmMenuDropdown from '@/canvas-ribbon/CanvasLlmMenuDropdown.vue'
import { useAuthStore } from '@/stores/auth'
import type { User } from '@/types'

vi.mock('@/utils/apiClient', () => ({
  apiRequestJson: vi.fn(async () => ({
    models: {
      express: 'deepseek-v4.1-flash',
      'qwen3.8-flash': 'qwen3.8-flash',
      'qwen3-max': 'qwen3.8-max',
      kimi: 'glm-5-3-flash',
      doubao21: 'doubao-seed-2-1-turbo',
    },
  })),
}))

function mountMenu(testId: string, touch = false, pinia = createPinia()) {
  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(CanvasLlmMenuDropdown, { testId, touch })
  app.use(pinia)
  app.mount(host)
  return { host, app }
}

describe('CanvasLlmMenuDropdown', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
    window.matchMedia = vi.fn().mockImplementation(() => ({
      matches: false,
      media: '',
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }))
  })

  it('shows the DeepSeek mark and Express until the user opens the model list', async () => {
    const { host, app } = mountMenu('mobile-canvas-llm-menu', true)
    await nextTick()

    const button = host.querySelector('.mm-llm-menu-btn')
    expect(button?.getAttribute('data-llm')).toBe('express')
    expect(button?.querySelector('img')?.getAttribute('src')).toContain('DeepSeek')
    expect(button?.querySelector('.mm-llm-menu-btn__label')?.textContent).toBe('Express')
    expect(host.querySelector('[data-testid="mobile-canvas-llm-menu"]')).toBeTruthy()

    button?.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await nextTick()

    const menuText = document.body.textContent ?? ''
    expect(menuText).toContain('Express')
    expect(menuText).toContain('Balanced')
    expect(menuText).toContain('Max')
    expect(menuText).toContain('Doubao')
    expect(menuText).toContain('deepseek-v4.1-flash')

    app.unmount()
    host.remove()
  })

  it('shows only the saved member model after a custom channel is on', async () => {
    const pinia = createPinia()
    const auth = useAuthStore(pinia)
    auth.user = {
      id: '4',
      personalLlmEnabled: true,
      personalLlmModel: 'glm-5.4',
      personalLlmProvider: 'zhipu',
    } as User
    const { host, app } = mountMenu('mindmap-ribbon-llm-menu', false, pinia)
    await nextTick()

    const button = host.querySelector('.mm-llm-menu-btn')
    expect(button?.getAttribute('data-llm')).toBe('qwen')
    expect(button?.querySelector('.mm-llm-menu-btn__label')?.textContent).toBe('glm-5.4')
    expect(button?.querySelector('img')?.getAttribute('src')).toContain('Zhipu')

    button?.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await nextTick()

    const menuText = document.body.textContent ?? ''
    expect(menuText).toContain('glm-5.4')
    expect(menuText).not.toContain('Express')
    expect(menuText).not.toContain('Balanced')
    expect(menuText).not.toContain('Max')
    expect(menuText).not.toContain('Doubao')
    expect(menuText).not.toContain('deepseek-v4.1-flash')

    app.unmount()
    host.remove()
  })
})
