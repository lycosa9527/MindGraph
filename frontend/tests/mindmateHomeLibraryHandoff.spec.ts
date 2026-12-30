import { describe, expect, it } from 'vitest'

import { mapDifyMessagesToMindMate } from '@/stores/mindmateActiveThread'
import { stripHomeLibraryHandoff } from '@/utils/mindmateHomeLibraryHandoff'
import { formatSeminarShareLine } from '@/utils/mindmateSeminarShare'

const preview = '![导图](/api/temp_images/dingtalk_abcd1234_1.png)'
const handoff = `${preview}\nMG_HOME_SAVE:eyJkaWFncmFtX3R5cGUiOiJtaW5kX21hcCJ9\nMG_HOME_SAVE_END`

describe('stripHomeLibraryHandoff', () => {
  it('hides a complete handoff block from the diagram reply', () => {
    expect(stripHomeLibraryHandoff(handoff)).toBe(preview)
  })

  it('hides an unfinished handoff while the payload is still streaming', () => {
    expect(stripHomeLibraryHandoff(`${preview}\nMG_HOME_SAVE:eyJkaWFn`)).toBe(preview)
  })
})

describe('history and share copy', () => {
  it('maps Dify history without the stored spec payload', () => {
    const mapped = mapDifyMessagesToMindMate([
      {
        id: 'msg-1',
        query: '绘制光合作用思维导图',
        answer: handoff,
        created_at: 1,
      },
    ])
    expect(mapped[1]?.content).toBe(preview)
    expect(mapped[1]?.content).not.toContain('MG_HOME_SAVE')
  })

  it('keeps the diagram image in share copy and drops the handoff block', () => {
    const line = formatSeminarShareLine(handoff, (key) => key)
    expect(line.kind).toBe('diagram')
    expect(line.content).toContain(preview)
    expect(line.content).not.toContain('MG_HOME_SAVE')
  })
})
