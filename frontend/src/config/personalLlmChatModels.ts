/**
 * Split a provider catalog into chat, speech-to-text, and text-to-speech.
 * Embedding and rerank stay out of every list.
 */

export type PersonalModelKind = 'chat' | 'asr' | 'tts' | 'skip'

const SKIP_MODEL =
  /embed|rerank|bge-|gte-|captioner|ocr|kolors|flux|stable-diffusion|wan2|text-to-image|image|hailuo|kling|sora|vidu|pixverse/i
const ASR_MODEL =
  /asr|whisper|sensevoice|paraformer|fun-asr|transcribe|speech-to-text|(^|[/._-])stt([/._-]|$)/i
const TTS_MODEL =
  /tts|cosyvoice|fish-speech|fishaudio|indextts|chattts|sambert|melotts|f5-tts|gpt-sovits|spark-tts|voice-clone|voice-design|voicedesign|voiceclone/i

export function personalModelKind(id: string): PersonalModelKind {
  const name = id.trim()
  if (!name || SKIP_MODEL.test(name)) {
    return 'skip'
  }
  if (ASR_MODEL.test(name)) {
    return 'asr'
  }
  if (TTS_MODEL.test(name)) {
    return 'tts'
  }
  return 'chat'
}
