/**
 * Map live ASR speaker slots onto seminar participants, plus guests typed in by hand.
 */

export function normalizeFaceChatPersonName(name: string): string {
  return name.trim().replace(/[：:]\s*$/, '')
}

export function faceChatPersonNamesMatch(left: string, right: string): boolean {
  const a = normalizeFaceChatPersonName(left)
  const b = normalizeFaceChatPersonName(right)
  if (!a || !b) return false
  return a.toLocaleLowerCase() === b.toLocaleLowerCase()
}

export function uniqueFaceChatPersonNames(names: readonly string[]): string[] {
  const seen = new Set<string>()
  const unique: string[] = []
  for (const raw of names) {
    const name = normalizeFaceChatPersonName(raw)
    if (!name) continue
    const key = name.toLocaleLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    unique.push(name)
  }
  return unique
}

export function faceChatRosterNames(members: readonly { name?: string | null }[]): string[] {
  return uniqueFaceChatPersonNames(members.map((member) => String(member.name ?? '')))
}

export function faceChatGuestNames(
  assignedNames: readonly string[],
  rosterNames: readonly string[]
): string[] {
  const roster = new Set(
    uniqueFaceChatPersonNames(rosterNames).map((name) => name.toLocaleLowerCase())
  )
  return uniqueFaceChatPersonNames(assignedNames).filter(
    (name) => !roster.has(name.toLocaleLowerCase())
  )
}

export function collectTurnSpeakerIds(turns: readonly { speakerId?: number | null }[]): number[] {
  const ids = new Set<number>()
  for (const turn of turns) {
    const speakerId = turn.speakerId
    if (typeof speakerId === 'number' && Number.isInteger(speakerId) && speakerId >= 0) {
      ids.add(speakerId)
    }
  }
  return [...ids].sort((a, b) => a - b)
}

export function mergeAppearedSpeakerIds(
  seen: readonly number[],
  turns: readonly { speakerId?: number | null }[]
): number[] {
  return collectTurnSpeakerIds([...seen.map((speakerId) => ({ speakerId })), ...turns])
}

export function nextFaceChatSpeakerId(
  speakerIds: readonly number[],
  turns: readonly { speakerId?: number | null }[]
): number {
  let maxId = -1
  for (const speakerId of [...speakerIds, ...collectTurnSpeakerIds(turns)]) {
    if (speakerId > maxId) maxId = speakerId
  }
  return maxId + 1
}

export function speakerIdMappedToName(
  speakerIds: readonly number[],
  currentSpeakerId: number,
  personName: string,
  nameForSpeaker: (speakerId: number) => string
): number | null {
  const target = normalizeFaceChatPersonName(personName)
  if (!target) return null
  for (const speakerId of speakerIds) {
    if (speakerId === currentSpeakerId) continue
    if (faceChatPersonNamesMatch(nameForSpeaker(speakerId), target)) return speakerId
  }
  return null
}
