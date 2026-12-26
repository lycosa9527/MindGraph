import type { PlayerData } from './deck'

export type PlayerPosition = {
  index: number
  revealed: number
  notes: boolean
}

export function mountPlayer(
  host: HTMLElement,
  data: PlayerData,
  css: string,
  canvas?: HTMLElement | null,
  playback?: { initial?: PlayerPosition; onChange: (position: PlayerPosition) => void }
): () => void
