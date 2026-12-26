/** Keep every selected design reference represented, even when several skills share a request. */
export function fitSkillGuidance(text: string, budget: number): string {
  if (budget <= 0) return ''
  if (text.length <= budget) return text
  const [main, ...references] = text.split(/\n\n(?=## references\/[\p{L}\p{N}_-]+\.md\n)/u)
  const clip = (part: string, size: number) => part.slice(0, size).replace(/[\uD800-\uDBFF]$/, '')
  if (!references.length) return clip(main, budget)

  // Divide the remaining space fairly. Short documents give their unused share
  // back to longer ones, without changing the reference priority order.
  const parts = [main, ...references.map((part) => `\n\n${part}`)]
  const lengths = parts.map((part) => part.length)
  lengths[0] = Math.min(
    main.length,
    Math.max(Math.floor((budget * 3) / 7), budget - (text.length - main.length))
  )
  let remaining = budget - lengths[0]
  const order = references.map((_, i) => i + 1).sort((a, b) => lengths[a] - lengths[b])
  for (const [index, i] of order.entries()) {
    lengths[i] = Math.min(lengths[i], Math.floor(remaining / (order.length - index)))
    remaining -= lengths[i]
  }
  return parts.map((part, i) => clip(part, lengths[i])).join('')
}
