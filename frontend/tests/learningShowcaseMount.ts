import { createPinia, setActivePinia } from 'pinia'
import { createApp, nextTick } from 'vue'
import { vi } from 'vitest'

import LearningSpaceShowcaseStage from '@/components/learningSpace/LearningSpaceShowcaseStage.vue'
import type { LearningSubmission } from '@/utils/learningSpaceApi'

vi.mock('@/components/showcase/ShowcaseInlineDiagramPreview.vue', () => ({
  default: {
    name: 'ShowcaseInlineDiagramPreview',
    props: ['spec', 'diagramType'],
    template: '<div class="preview-stub" />',
  },
}))

export function sampleSubmissions(count = 6): LearningSubmission[] {
  return Array.from({ length: count }, (_, index) => ({
    id: index + 1,
    assignment_id: 7,
    student_user_id: 100 + index,
    student_name: `学生${index + 1}`,
    diagram_id: `diagram-${index + 1}`,
    diagram_thumbnail: `/thumb-${index + 1}.png`,
    status: 'submitted',
    submitted_at: '2026-11-12T05:46:00Z',
    due_at_override: null,
  }))
}

function installMatchMedia(): void {
  if (typeof window.matchMedia === 'function') return
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener() {},
      removeListener() {},
      addEventListener() {},
      removeEventListener() {},
      dispatchEvent() {
        return false
      },
    }) as MediaQueryList
}

export async function mountStage(
  submissions = sampleSubmissions(),
): Promise<{ host: HTMLDivElement; app: ReturnType<typeof createApp> }> {
  installMatchMedia()
  const pinia = createPinia()
  setActivePinia(pinia)
  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(LearningSpaceShowcaseStage, {
    title: '在括号图中写出课文写了哪几个方面',
    submissions,
  })
  app.use(pinia)
  app.mount(host)
  await nextTick()
  return { host, app }
}

export function thumb(host: HTMLElement, index: number): HTMLButtonElement {
  const buttons = host.querySelectorAll<HTMLButtonElement>('[data-testid="learning-showcase-thumb"]')
  const button = buttons[index]
  if (!button) throw new Error(`missing thumb ${index}`)
  return button
}
