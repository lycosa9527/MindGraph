/** A strip of luminous artwork is scanned one column at a time onto two receding walls. */
const filmWidth = 1536
const filmHeight = 1024
const period = 9
const palette = [
  ['#2554fd', '#0880fb', '#16dfff', '#70fff6', '#a5afff'],
  ['#5026ff', '#ae38fa', '#ff306f', '#ff7541', '#ffdb9b'],
]

function noise() {
  let state = 18477
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0
    return state / 4294967296
  }
}

/** Bake the trails into the same film as the bands, so their heads share its perspective and clock. */
function exposeLasers(ctx: CanvasRenderingContext2D, side: number) {
  const hues = side === 0 ? ['#00d9ff', '#508bff', '#60ffea'] : ['#ff376f', '#ba66ff', '#ff8750']
  const lanes = [-0.09, 0.13, -0.16, 0.065, -0.12, 0.17, -0.06, 0.1]
  ctx.save()
  ctx.lineCap = 'round'
  for (let i = 0; i < 16; i++) {
    const lane = lanes[(i + 3 * side) % lanes.length] ?? 0
    const y = filmHeight * (0.5 + lane * (side ? -1 : 1) + (i > 7 ? 0.018 : 0))
    const color = hues[i % hues.length] ?? '#bafaff'
    const length = 180 + ((i * 71) % 160)
    const head = ((i + 0.45 * side) * filmWidth) / 16
    for (const x of [head - filmWidth, head, head + filmWidth]) {
      if (x < -48 || x > filmWidth + length) continue
      const trail = ctx.createLinearGradient(x - length, y, x, y)
      trail.addColorStop(0, color + '00')
      trail.addColorStop(0.55, color + '90')
      trail.addColorStop(0.86, color)
      trail.addColorStop(1, '#ffffff')
      ctx.strokeStyle = trail
      ctx.beginPath()
      ctx.moveTo(x - length, y)
      ctx.lineTo(x, y)
      for (const [width, alpha] of [
        [12, 0.09],
        [4, 0.34],
        [1.2, 1],
      ] as const) {
        ctx.globalAlpha = alpha
        ctx.lineWidth = width
        ctx.stroke()
      }
      ctx.save()
      ctx.translate(x, y)
      ctx.scale(4, 0.65)
      const bloom = ctx.createRadialGradient(0, 0, 0, 0, 0, 12)
      bloom.addColorStop(0, '#ffffff')
      bloom.addColorStop(0.15, color)
      bloom.addColorStop(0.45, color + '42')
      bloom.addColorStop(1, color + '00')
      ctx.fillStyle = bloom
      ctx.fillRect(-12, -12, 24, 24)
      ctx.restore()
    }
  }
  ctx.restore()
}

/** Wrap both ends so a scan can loop without a cut or a flash. */
function exposeFilm(film: HTMLCanvasElement) {
  film.width = filmWidth
  film.height = filmHeight * 2
  const ctx = film.getContext('2d')
  if (!ctx) return false
  const random = noise()
  for (const [side, colors] of palette.entries()) {
    ctx.save()
    ctx.translate(0, filmHeight * side)
    ctx.beginPath()
    ctx.rect(0, 0, filmWidth, filmHeight)
    ctx.clip()
    ctx.fillStyle = '#030511'
    ctx.fillRect(0, 0, filmWidth, filmHeight)
    ctx.globalCompositeOperation = 'lighter'
    for (let band = 0; band < 115; band++) {
      const y = random() * filmHeight
      const x = random() * filmWidth
      const span = (0.09 + random() * 0.46) * filmWidth
      const color = colors[Math.floor(random() ** 1.45 * colors.length)] ?? '#dcedff'
      const thickness = 5 + random() ** 2 * 72
      const bend = (random() - 0.5) * thickness * 1.4
      for (let line = 0; line < 18; line++) {
        const haze = line < 4
        const center = y + (random() - 0.5) * thickness
        const start = x + (random() - 0.5) * span * 0.5
        const end = start + span * (0.3 + random())
        ctx.globalAlpha = haze ? 0.055 : 0.06 + random() ** 3 * 0.76
        ctx.lineWidth = haze ? thickness * 1.4 : 0.5 + random() ** 3 * 4
        for (const offset of [-filmWidth, 0, filmWidth]) {
          const left = start + offset
          const right = end + offset
          if (right < 0 || left > filmWidth) continue
          const exposure = ctx.createLinearGradient(left, 0, right, 0)
          exposure.addColorStop(0, color + '00')
          exposure.addColorStop(0.38, color)
          exposure.addColorStop(1, color + '00')
          ctx.strokeStyle = exposure
          ctx.beginPath()
          ctx.moveTo(left, center)
          ctx.quadraticCurveTo((left + right) / 2, center + bend, right, center + bend * 0.25)
          ctx.stroke()
        }
      }
    }
    exposeLasers(ctx, side)
    ctx.restore()
  }
  return true
}

function projection(ctx: CanvasRenderingContext2D, width: number, height: number) {
  const center = Math.floor(width / 2)
  const slit = Math.max(2, Math.round(width * 0.016))
  const distance = Math.max(0, center - slit)
  const columns = Array.from({ length: distance }, (_, x) => {
    // Logarithmic sampling makes successive exposures accelerate away from the slit.
    const scale = 1 + (x / distance) * 3
    const span = filmHeight / scale
    return { offset: Math.log(scale) * 0.37, span, top: (filmHeight - span) / 2 }
  })
  const shade = ctx.createLinearGradient(0, 0, width, 0)
  shade.addColorStop(0.08, '#03051100')
  shade.addColorStop(0.37, '#030511a0')
  shade.addColorStop(0.5, '#030511fb')
  shade.addColorStop(0.63, '#030511a0')
  shade.addColorStop(0.92, '#03051100')
  const edges = ctx.createLinearGradient(0, 0, 0, height)
  edges.addColorStop(0, '#030511f5')
  edges.addColorStop(0.24, '#03051100')
  edges.addColorStop(0.76, '#03051100')
  edges.addColorStop(1, '#030511bf')
  return { width, height, columns, shade, edges }
}

export function createSlitScan(canvas: HTMLCanvasElement, film: HTMLCanvasElement) {
  const ctx = canvas.getContext('2d', { alpha: false })
  if (!ctx || !exposeFilm(film)) return
  let view = projection(ctx, canvas.width, canvas.height)
  return (seconds: number) => {
    const { width, height } = canvas
    if (width !== view.width || height !== view.height) view = projection(ctx, width, height)
    const { columns, shade, edges } = view
    const shift = (seconds % period) / period
    ctx.fillStyle = '#030511'
    ctx.fillRect(columns.length, 0, width - columns.length * 2, height)
    columns.forEach(({ offset, top, span }, x) => {
      const slice = ((1 + offset - shift) % 1) * (filmWidth - 1)
      const left = columns.length - x - 1
      ctx.drawImage(film, slice, top, 1, span, left, 0, 1, height)
      ctx.drawImage(film, slice, filmHeight + top, 1, span, width - left - 1, 0, 1, height)
    })
    ctx.fillStyle = shade
    ctx.fillRect(0, 0, width, height)
    ctx.fillStyle = edges
    ctx.fillRect(0, 0, width, height)
  }
}
