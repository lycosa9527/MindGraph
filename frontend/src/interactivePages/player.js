// This dependency-free ES module also ships verbatim in the offline teacher file.
export function mountPlayer(host, data, css, canvas = null, playback) {
  const { deck, labels, palette, theme } = data
  const shadow = host.shadowRoot || host.attachShadow({ mode: 'open' })
  const events = new AbortController()
  let pageEvents
  shadow.replaceChildren()
  function bounded(value, min, max) {
    return Math.min(max, Math.max(min, Number.isFinite(value) ? Math.trunc(value) : min))
  }
  function element(parent, tag, className, text = '') {
    const node = document.createElement(tag)
    node.className = className
    node.textContent = text
    parent.append(node)
    return node
  }
  function button(parent, className, text, label, action) {
    const node = element(parent, 'button', className, text)
    node.type = 'button'
    node.title = label
    node.setAttribute('aria-label', label)
    const { signal } = stage.contains(parent) ? pageEvents : events
    node.addEventListener('click', action, { signal })
    return node
  }
  element(shadow, 'style', '', css)
  const frame = element(shadow, 'div', `frame ${theme}`)
  for (const key of ['primary', 'accent', 'text', 'background']) {
    if (/^#[a-f0-9]{6}$/i.test(palette[key])) frame.style.setProperty(`--${key}`, palette[key])
  }
  const stage = element(frame, 'section', 'stage')
  stage.setAttribute('aria-live', 'polite')
  const nav = element(frame, 'nav', 'nav')
  const count = deck.slides.length
  let index = bounded(playback?.initial?.index, 0, count)
  let revealed = 0
  let onCanvas = false
  function notify() {
    playback?.onChange({ index, revealed, notes: !notes.hidden })
  }
  const number = (n) => String(n).padStart(2, '0')
  const home = button(nav, 'home', '⌂', labels.overview, () => go(0))
  const previous = button(nav, 'arrow', '←', labels.previous, () => go(index - 1))
  const progress = element(nav, 'div', 'progress')
  const counter = element(nav, 'span', 'counter')
  const next = button(nav, 'arrow', '→', labels.next, advance)
  const notes = element(frame, 'aside', 'notes')
  const noteButton = button(nav, 'note', labels.notes, labels.notes, () => {
    if (noteButton.hidden) return
    setNotes(notes.hidden)
    notify()
  })
  function setNotes(open) {
    notes.hidden = !open
    noteButton.setAttribute('aria-expanded', String(open))
  }
  const points = [deck, ...deck.slides].map((slide, i) =>
    button(progress, 'point', '', `${i + 1} · ${slide.title}`, () => go(i))
  )
  if (canvas) {
    const inert = canvas.inert
    const pointerEvents = host.style.pointerEvents
    events.signal.addEventListener('abort', () => {
      canvas.inert = inert
      host.style.pointerEvents = pointerEvents
    })
    const back = button(shadow, 'back', `← ${labels.back}`, labels.back, () => toggleCanvas(false))
    button(nav, 'diagram', labels.diagram, labels.diagram, () => toggleCanvas(true))
    function toggleCanvas(value) {
      onCanvas = value
      canvas.inert = !value
      frame.hidden = value
      back.hidden = !value
      host.style.pointerEvents = value ? 'none' : 'auto'
      if (!value) host.focus()
    }
    toggleCanvas(false)
  }
  if (document.fullscreenEnabled) {
    const screen = canvas ? document.documentElement : host
    button(nav, 'fullscreen', '⛶', labels.fullscreen, async () => {
      try {
        if (document.fullscreenElement === screen) await document.exitFullscreen()
        else await screen.requestFullscreen()
      } catch {
        // A denied request or a preview removed mid-transition must not interrupt playback.
        if (!events.signal.aborted) host.focus({ preventScroll: true })
      }
    })
  }
  function cover(page) {
    const heading = element(page, 'header', 'heading')
    element(heading, 'div', 'rule')
    element(heading, 'h1', '', deck.title)
    if (deck.subtitle) element(heading, 'p', 'subtitle', deck.subtitle)
    button(heading, 'start', '→', labels.next, advance)
    const directory = element(page, 'div', 'directory')
    deck.slides.forEach((slide, i) => {
      const link = button(directory, 'link', '', slide.title, () => go(i + 1))
      element(link, 'span', 'number', number(i + 1))
      element(link, 'span', 'link-title', slide.title)
    })
  }
  function content(page, slide, initialRevealed) {
    element(page, 'div', 'eyebrow', `${number(index)}   /   ${deck.title}`)
    element(page, 'h2', '', slide.title)
    const list = element(page, 'div', 'items')
    list.style.setProperty(
      '--columns',
      slide.items.length === 4 ? 2 : Math.min(slide.items.length, 3)
    )
    slide.items.forEach((item, i) => {
      const card = element(list, 'div', 'item')
      card.style.setProperty('--delay', `${i * 55}ms`)
      element(card, 'span', 'number', number(i + 1))
      element(card, 'span', 'copy', item)
    })
    if (slide.layout === 'question' || slide.layout === 'steps') {
      revealed = bounded(initialRevealed, slide.layout === 'steps' ? 1 : 0, slide.items.length)
      const reveal = button(page, 'reveal', '', labels.reveal, () => {
        if (reveal.hidden) return
        revealed++
        update()
        if (reveal.hidden) host.focus({ preventScroll: true })
        else reveal.scrollIntoView?.({ block: 'nearest' })
        notify()
      })
      function update() {
        for (const [i, item] of Array.from(list.children).entries()) item.hidden = i >= revealed
        reveal.hidden = revealed === slide.items.length
        next.disabled = index === count && reveal.hidden
        reveal.textContent = `${labels.reveal}   ${revealed} / ${slide.items.length}`
      }
      update()
    }
  }
  function advance() {
    const reveal = stage.querySelector('.reveal:not([hidden])')
    if (reveal) reveal.click()
    else go(index + 1)
  }
  function go(target) {
    if (target < 0 || target > count || target === index) return
    index = target
    render()
    if (target !== 0 && !shadow.activeElement) host.focus({ preventScroll: true })
    notify()
  }
  function render(initial) {
    const slide = deck.slides[index - 1]
    revealed = 0
    pageEvents?.abort()
    pageEvents = new AbortController()
    stage.replaceChildren()
    const page = element(stage, 'article', slide ? slide.layout : 'cover')
    if (slide) content(page, slide, initial?.revealed)
    else cover(page)
    stage.scrollTop = 0
    home.disabled = previous.disabled = !index
    noteButton.hidden = !slide?.notes
    setNotes(!noteButton.hidden && initial?.notes === true)
    notes.textContent = slide?.notes || ''
    counter.textContent = `${number(index + 1)} / ${number(count + 1)}`
    points.forEach((point, i) => point.setAttribute('aria-current', String(i === index)))
    next.disabled = index === count && !stage.querySelector('.reveal:not([hidden])')
  }
  function keydown(event) {
    if (onCanvas || event.altKey || event.ctrlKey || event.metaKey) return
    if (event.key === ' ' && shadow.activeElement?.tagName === 'BUTTON') return
    switch (event.key) {
      case 'Home':
        go(0)
        break
      case 'End':
        go(count)
        break
      case 'ArrowLeft':
      case 'PageUp':
        go(index - 1)
        break
      case 'ArrowRight':
      case 'PageDown':
      case ' ':
        advance()
        break
      default:
        return
    }
    event.preventDefault()
    event.stopImmediatePropagation()
  }
  const target = canvas ? window : host
  target.addEventListener('keydown', keydown, { capture: true, signal: events.signal })
  render(playback?.initial)
  return () => {
    pageEvents.abort()
    events.abort()
    if (frame.parentNode === shadow) shadow.replaceChildren()
  }
}
