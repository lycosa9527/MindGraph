/**
 * Narration voices on DashScope qwen3-tts-flash. Names are the catalog labels.
 * Dialect voices stay out of this list; the server still accepts any flash voice.
 */
export const COURSE_VOICE_DEFAULT = 'Cherry'

export const COURSE_VOICES: readonly { id: string; name: string }[] = [
  { id: 'Cherry', name: '芊悦' },
  { id: 'Serena', name: '苏瑶' },
  { id: 'Chelsie', name: '千雪' },
  { id: 'Maia', name: '四月' },
  { id: 'Elias', name: '墨讲师' },
  { id: 'Neil', name: '阿闻' },
  { id: 'Ethan', name: '晨煦' },
  { id: 'Kai', name: '凯' },
  { id: 'Moon', name: '月白' },
  { id: 'Jennifer', name: '詹妮弗' },
  { id: 'Ryan', name: '甜茶' },
  { id: 'Katerina', name: '卡捷琳娜' },
]
