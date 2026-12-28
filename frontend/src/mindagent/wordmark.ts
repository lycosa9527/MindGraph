// Perimeters are rounded SVG lengths in viewBox units. Counters belong only to the fill.
const n =
  'M0 43V11H7V16C9 12 12.7 10.4 17.3 10.4C24.5 10.4 29 15.2 29 23V43H21.6V24.2C21.6 19.3 19.1 16.9 15 16.9C10.7 16.9 7.4 20 7.4 25V43Z'
const bowl =
  'M8 27C8 33.4 11.1 37.3 16.3 37.3C21.4 37.3 24.7 33.4 24.7 27S21.4 16.7 16.3 16.7C11.1 16.7 8 20.6 8 27Z'

export const letters = [
  {
    letter: 'M',
    x: 0,
    color: '#16eaff',
    perimeter: 323,
    outline: 'M0 43V0H9.5L24 32L38.5 0H48V43H40.6V12.4L27.1 42.2H20.9L7.4 12.4V43Z',
  },
  {
    letter: 'i',
    x: 54,
    color: '#27deff',
    perimeter: 79,
    outline: 'M0 43V11H7.4V43Z',
    dot: 'M-.6 2.4A4.3 4.3 0 1 1 8 2.4A4.3 4.3 0 1 1-.6 2.4Z',
  },
  { letter: 'n', x: 67, color: '#54c5ff', outline: n, perimeter: 171 },
  {
    letter: 'd',
    x: 100,
    color: '#829bff',
    perimeter: 154,
    outline:
      'M.4 27C.4 16.8 6 10.4 14 10.4C19.2 10.4 22.5 13 24.3 16V-1H31.7V43H24.5V38C22.6 41.2 19 43.6 14 43.6C6 43.6 .4 37.2 .4 27Z',
    counter: bowl,
  },
  {
    letter: 'A',
    x: 135,
    color: '#b891ff',
    perimeter: 156,
    outline: 'M0 43L15.6 0H25L40.6 43H32.5L29.1 33H11.5L8.1 43Z',
    counter: 'M13.6 26.7L20.3 7.3L27 26.7Z',
  },
  {
    letter: 'g',
    x: 176,
    color: '#ed78ff',
    perimeter: 192,
    outline:
      'M.4 27C.4 16.8 6 10.4 14 10.4C19 10.4 22.6 12.8 24.5 16V11H31.7V42C31.7 51.1 25.3 56 15.8 56C8 56 3 53.2 1.1 47.8L8 46C9.2 48.7 12 50.1 16 50.1C21.4 50.1 24.3 47.5 24.3 42V38C22.5 41 19.2 43.6 14 43.6C6 43.6 .4 37.2 .4 27Z',
    counter: bowl,
  },
  {
    letter: 'e',
    x: 212,
    color: '#ff6ccd',
    perimeter: 150,
    outline:
      'M.3 27C.3 17.1 6.5 10.4 15.9 10.4C25 10.4 31 16.5 31 26.9V29.2H7.7C8.1 34.7 11.3 37.7 16.4 37.7C20 37.7 22.4 36.3 23.7 33.6L30.4 35C28.5 40.4 23.4 43.7 16.2 43.7C6.3 43.7 .3 37.2 .3 27Z',
    counter: 'M7.8 24C8.4 19.3 11.4 16.3 16 16.3C20.7 16.3 23.5 19.4 23.7 24Z',
  },
  { letter: 'n', x: 247, color: '#ff6799', outline: n, perimeter: 171 },
  {
    letter: 't',
    x: 279,
    color: '#ff9072',
    perimeter: 131,
    outline:
      'M0 11H5V3H12.4V11H19.9V17H12.4V32.8Q12.4 38.3 19.5 36.5L20.7 42.6C11.6 45.1 5 42.4 5 33.4V17H0Z',
  },
]

export const cycleMs = 25_500
export const trailLength = 32

// The dot is a separate exterior, unlike the holes inside d, A, g and e.
const edges = letters.flatMap(({ x, color, outline, perimeter, dot }) => {
  const parts = [{ x, color, path: outline, perimeter }]
  if (dot) parts.push({ x, color, path: dot, perimeter: 27 })
  return parts
})
const distance = edges.reduce((sum, edge) => sum + edge.perimeter, trailLength)

export function outerTrace(elapsedMs: number) {
  let head = ((elapsedMs % cycleMs) / (cycleMs * 0.9)) * distance
  const visible = []
  for (const edge of edges) {
    if (head <= 0) break
    if (head < edge.perimeter + trailLength) visible.push({ ...edge, head })
    head -= edge.perimeter
  }
  return visible
}
