import { describe, expect, it } from 'vitest'

import { loadMindMapSpec } from '@/stores/specLoader/mindMap'

describe('course map playback anchors', () => {
  it('keeps distinct clickable IDs when the same idea appears twice in the lesson', () => {
    const branch = 'b365a4b8-47a4-5736-8a05-04817f9ca4fc'
    const example = '5e37c468-c23c-5b64-a3f9-1103dfc34c19'
    const recap = '54936633-bcad-5d80-b9e7-697e93b72ef3'
    const spec = {
      topic: '00:00 · Lesson',
      children: [
        {
          uid: branch,
          text: '00:05 · Introduction',
          children: [{ uid: example, text: '01:07 · Example', children: [] }],
        },
        { uid: recap, text: '05:03 · Example', children: [] },
      ],
    }
    const { nodes } = loadMindMapSpec(spec, { canvasMode: 'v2' })
    expect(new Set(nodes.map((node) => node.id))).toEqual(
      new Set(['topic', branch, example, recap])
    )
    expect(nodes.find((node) => node.id === example)?.text).toBe('01:07 · Example')
  })
})
