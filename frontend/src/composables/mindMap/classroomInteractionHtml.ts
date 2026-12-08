/**
 * Standalone classroom page: the mind map stays a diagram, and the three
 * activities share it as tasks on the right.
 */
import type {
  ClassroomInteractionCopy,
  ClassroomInteractionMode,
  ClassroomSceneEdge,
  ClassroomSceneNode,
  ClassroomTourStep,
} from '@/composables/mindMap/classroomInteraction'

export interface ClassroomLessonTask {
  id: string
  label: string
  /** tour steps through the map; blank and drag are the practice tasks. */
  kind: 'tour' | 'blank' | 'drag' | 'draw' | 'spark' | 'compare' | 'refine'
  steps: ClassroomTourStep[]
}

export interface ClassroomLessonBrief {
  title: string
  meta: string
  tasks: ClassroomLessonTask[]
  /** Teacher's extra requirements, shown on the page rail. */
  notes: string
  feedback: string[]
  scoreLabel: string
  levelHigh: string
  levelMid: string
  levelLow: string
  commentOk: string
  commentBad: string
}

export interface ClassroomInteractionPage {
  nodes: ClassroomSceneNode[]
  edges: ClassroomSceneEdge[]
  steps: ClassroomTourStep[]
  start: ClassroomInteractionMode | string
  copy: ClassroomInteractionCopy
  brief?: ClassroomLessonBrief
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

export function buildClassroomInteractionHtml(page: ClassroomInteractionPage): string {
  const payload = JSON.stringify(page).replace(/</g, '\\u003c')
  return `<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${escapeHtml(page.copy.pageTitle)}</title>
<style>
  :root { color-scheme: light; --ink:#1c1917; --muted:#57534e; --line:#e7e5e4; --paper:#f5f5f4; --card:#fff; --accent:#1d4ed8; }
  * { box-sizing: border-box; }
  html, body { height: 100%; margin: 0; }
  body { font: 16px/1.5 "Segoe UI", "PingFang SC", "Noto Sans SC", sans-serif; color: var(--ink); background: var(--paper); }
  .app { display: grid; grid-template-columns: minmax(0, 1fr) 340px; height: 100%; }
  .stage { min-width: 0; min-height: 0; padding: 12px; }
  .canvas { position: relative; height: 100%; overflow: hidden; touch-action: none; background: var(--card); border: 1px solid var(--line); border-radius: 16px; }
  .world { position: absolute; top: 0; left: 0; transform-origin: 0 0; }
  .world svg { position: absolute; inset: 0; overflow: visible; }
  .node { position: absolute; display: flex; align-items: center; justify-content: center; border-style: solid; text-align: center; line-height: 1.25; overflow: hidden; box-sizing: border-box; }
  .node.is-dim { opacity: 0.28; }
  .node.is-lit { box-shadow: 0 0 0 4px rgba(34, 197, 94, 0.85); z-index: 2; }
  .node.is-blank { border-style: dashed; }
  .node.is-drop { box-shadow: 0 0 0 3px var(--accent); }
  .node.is-ok { box-shadow: 0 0 0 4px rgba(22, 163, 74, 0.9); }
  .node.is-bad { box-shadow: 0 0 0 4px rgba(220, 38, 38, 0.9); }
  .node input { width: 100%; border: 0; background: transparent; text-align: center; font: inherit; color: var(--ink); outline: none; }
  .rail { min-height: 0; display: flex; flex-direction: column; gap: 12px; padding: 14px; background: var(--card); border-left: 1px solid var(--line); }
  .tasks { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .tasks button, .nav button, .voice button { font: inherit; cursor: pointer; border-radius: 10px; }
  .tasks button { border: 1px solid var(--line); background: #fafaf9; color: var(--muted); padding: 10px 8px; }
  .tasks button.is-on { border-color: #bfdbfe; background: #eff6ff; color: #1e3a8a; font-weight: 700; }
  .meta, .kicker, .notes { margin: 0; color: var(--muted); font-size: 13px; }
  .notes { color: var(--ink); white-space: pre-wrap; }
  h1 { margin: 0; font-size: 22px; line-height: 1.3; }
  .body { margin: 0; white-space: pre-wrap; }
  .voice, .nav { display: flex; gap: 8px; }
  .voice button, .nav button { flex: 1; border: 1px solid var(--line); background: #fff; padding: 8px; }
  .nav button.is-primary { border-color: var(--accent); background: var(--accent); color: #fff; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; min-height: 36px; }
  .chip { border: 1px solid #bfdbfe; background: #eff6ff; color: #1e3a8a; border-radius: 999px; padding: 6px 12px; cursor: grab; }
  .status { min-height: 1.4em; margin: 0; font-weight: 650; }
  .status.is-ok { color: #15803d; }
  .status.is-bad { color: #b91c1c; }
  .ink { position: absolute; inset: 0; overflow: visible; pointer-events: none; }
  .ink path { fill: none; stroke: #1d4ed8; stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }
  @media (max-width: 760px) { .app { grid-template-columns: 1fr; grid-template-rows: minmax(280px, 46vh) auto; } .rail { border-left: 0; border-top: 1px solid var(--line); } }
</style>
</head>
<body>
<div class="app">
  <div class="stage"><div class="canvas" id="canvas"><div class="world" id="world"></div></div></div>
  <aside class="rail">
    <p class="meta" id="meta"></p>
    <p class="notes" id="notes" hidden></p>
    <div class="tasks" id="tasks"></div>
    <p class="kicker" id="kicker"></p>
    <h1 id="title"></h1>
    <p class="body" id="body"></p>
    <div class="voice">
      <button type="button" id="voice"></button>
      <button type="button" id="replay"></button>
    </div>
    <div class="chips" id="chips" hidden></div>
    <p class="status" id="status"></p>
    <div class="nav">
      <button type="button" id="prev"></button>
      <button type="button" id="next" class="is-primary"></button>
    </div>
  </aside>
</div>
<script type="application/json" id="payload">${payload}</script>
<script>
(function () {
  const page = JSON.parse(document.getElementById('payload').textContent)
  const copy = page.copy
  const nodes = page.nodes
  const byId = Object.fromEntries(nodes.map((node) => [node.id, node]))
  const tasks = (page.brief && page.brief.tasks && page.brief.tasks.length)
    ? page.brief.tasks
    : [
        { id: 'slides', label: copy.slides, kind: 'tour', steps: page.steps },
        { id: 'blanks', label: copy.blanks, kind: 'blank', steps: [] },
        { id: 'drag', label: copy.drag, kind: 'drag', steps: [] }
      ]
  const state = { task: page.start, step: 0, voiceOn: true, selected: '', marks: {}, ink: [], revealed: false }
  let view = { x: 0, y: 0, scale: 1 }
  let stroke = null
  let originX = 0
  let originY = 0
  let layoutW = 1
  let layoutH = 1
  const canvasEl = document.getElementById('canvas')
  const world = document.getElementById('world')

  function esc(text) {
    return String(text || '').replace(/[&<>"]/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]))
  }

  function bounds() {
    const xs = nodes.flatMap((node) => [node.x, node.x + node.w])
    const ys = nodes.flatMap((node) => [node.y, node.y + node.h])
    page.edges.forEach((edge) => {
      if (!edge.d) return
      const nums = edge.d.match(/-?\\d*\\.?\\d+/g) || []
      for (let i = 0; i + 1 < nums.length; i += 2) {
        xs.push(Number(nums[i]))
        ys.push(Number(nums[i + 1]))
      }
    })
    originX = Math.min(...xs) - 28
    originY = Math.min(...ys) - 28
    layoutW = Math.max(...xs) - originX + 28
    layoutH = Math.max(...ys) - originY + 28
  }

  function handlePoint(node, side) {
    const cy = node.y + node.h / 2
    const cx = node.x + node.w / 2
    if (side === 'left') return [node.x, cy]
    if (side === 'right') return [node.x + node.w, cy]
    if (side === 'top') return [cx, node.y]
    return [cx, node.y + node.h]
  }

  function bezier(x1, y1, from, x2, y2, to) {
    const dx = Math.max(Math.abs(x2 - x1) * 0.25, 24)
    const dy = Math.max(Math.abs(y2 - y1) * 0.25, 24)
    const bend = (side, amount) => side === 'left' ? -amount : side === 'right' ? amount : 0
    const lift = (side, amount) => side === 'top' ? -amount : side === 'bottom' ? amount : 0
    const c1x = x1 + bend(from, dx)
    const c1y = y1 + lift(from, dy)
    const c2x = x2 + bend(to, dx)
    const c2y = y2 + lift(to, dy)
    return 'M ' + x1 + ' ' + y1 + ' C ' + c1x + ' ' + c1y + ', ' + c2x + ' ' + c2y + ', ' + x2 + ' ' + y2
  }

  function activeTask() {
    return tasks.find((task) => task.id === state.task) || tasks[0]
  }

  function activeSteps() {
    const task = activeTask()
    return task && task.steps && task.steps.length ? task.steps : page.steps
  }

  function taskKind() {
    const task = activeTask()
    if (task && task.kind) return task.kind
    if (state.task === 'blanks') return 'blank'
    if (state.task === 'drag') return 'drag'
    return 'tour'
  }

  function focusIds() {
    if (taskKind() !== 'tour') return null
    const steps = activeSteps()
    const ids = steps[state.step] && steps[state.step].ids
    return ids && ids.length ? new Set(ids) : null
  }

  function practicing() {
    const kind = taskKind()
    return kind === 'blank' || kind === 'drag'
  }

  function mapCovered() {
    const kind = taskKind()
    if (kind === 'spark' || kind === 'refine') return true
    return kind === 'draw' && !state.revealed
  }

  function canInk() {
    const kind = taskKind()
    if (kind === 'refine') return true
    return kind === 'draw' && !state.revealed
  }

  function keepsInk(kind) {
    return kind === 'spark' || kind === 'draw' || kind === 'compare' || kind === 'refine'
  }

  function fit() {
    const pad = 16
    const scale = Math.min((canvasEl.clientWidth - pad * 2) / layoutW, (canvasEl.clientHeight - pad * 2) / layoutH)
    const safe = Number.isFinite(scale) && scale > 0 ? scale : 1
    const x = (canvasEl.clientWidth - layoutW * safe) / 2
    const y = (canvasEl.clientHeight - layoutH * safe) / 2
    view = { x: x, y: y, scale: safe }
    world.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + safe + ')'
  }

  function inkMarkup() {
    return state.ink.map((points) => {
      if (!points.length) return ''
      const d = points.map((point, index) => (index ? 'L ' : 'M ') + point.x + ' ' + point.y).join(' ')
      return '<path d="' + d + '" />'
    }).join('')
  }

  function renderDiagram() {
    const focus = focusIds()
    const paths = page.edges.map((edge) => {
      const source = byId[edge.source]
      const target = byId[edge.target]
      let d = edge.d
      if (!d) {
        if (!source || !target) return ''
        const a = handlePoint(source, edge.sourceSide)
        const b = handlePoint(target, edge.targetSide)
        d = bezier(a[0], a[1], edge.sourceSide, b[0], b[1], edge.targetSide)
      }
      if (mapCovered()) return ''
      const members = edge.ids && edge.ids.length ? edge.ids : [edge.source, edge.target].filter(Boolean)
      const dim = focus && members.length > 0 && members.every((id) => !focus.has(id))
      const opacity = (edge.opacity == null ? 0.9 : edge.opacity) * (dim ? 0.3 : 1)
      return '<path d="' + d + '" fill="none" stroke="' + edge.color + '" stroke-width="' + (edge.width || 2) + '" stroke-linecap="' + (edge.linecap || 'butt') + '" stroke-linejoin="round" opacity="' + opacity + '" />'
    }).join('')
    const boxes = nodes.map((node) => {
      if (mapCovered() && !node.topic) return ''
      const mark = state.marks[node.id] || ''
      const classes = ['node']
      if (focus && !focus.has(node.id)) classes.push('is-dim')
      if (focus && focus.has(node.id)) classes.push('is-lit')
      if (practicing() && !node.topic) classes.push('is-blank')
      if (mark === 'ok') classes.push('is-ok')
      if (mark === 'bad') classes.push('is-bad')
      const label = practicing() && !node.topic && taskKind() === 'blank'
        ? '<input data-id="' + esc(node.id) + '" value="' + esc(node.placed) + '" placeholder="?" />'
        : esc(practicing() && !node.topic ? (node.placed || '?') : node.text)
      const ring = (mark || (focus && focus.has(node.id))) ? '' : (node.shadow ? 'box-shadow:' + node.shadow + ';' : '')
      const family = node.fontFamily && node.fontFamily !== 'inherit' ? 'font-family:' + node.fontFamily + ';' : ''
      return '<div class="' + classes.join(' ') + '" data-id="' + node.id + '" style="left:' + (node.x - originX) + 'px;top:' + (node.y - originY) + 'px;width:' + node.w + 'px;height:' + node.h + 'px;background:' + node.fill + ';border-color:' + node.border + ';color:' + node.color + ';border-radius:' + node.radius + 'px;border-width:' + (node.borderWidth || 0) + 'px;font-size:' + (node.fontSize || 14) + 'px;font-weight:' + (node.fontWeight || 500) + ';padding:' + (node.padding || '0') + ';' + family + ring + '">' + label + '</div>'
    }).join('')
    world.innerHTML = '<svg width="' + layoutW + '" height="' + layoutH + '"><g transform="translate(' + (-originX) + ',' + (-originY) + ')">' + paths + '</g></svg>' + boxes + '<svg class="ink" width="' + layoutW + '" height="' + layoutH + '">' + inkMarkup() + '</svg>'
    world.style.width = layoutW + 'px'
    world.style.height = layoutH + 'px'
    world.querySelectorAll('input').forEach((input) => {
      input.addEventListener('input', () => {
        const node = byId[input.dataset.id]
        if (node) node.placed = input.value
      })
    })
    world.querySelectorAll('.node').forEach((el) => {
      el.addEventListener('dragover', (event) => {
        if (taskKind() !== 'drag') return
        const node = byId[el.dataset.id]
        if (!node || node.topic) return
        event.preventDefault()
        el.classList.add('is-drop')
      })
      el.addEventListener('dragleave', () => el.classList.remove('is-drop'))
      el.addEventListener('drop', (event) => {
        event.preventDefault()
        el.classList.remove('is-drop')
        placeChip(el.dataset.id, event.dataTransfer.getData('text/plain'))
      })
      el.addEventListener('click', () => {
        if (taskKind() === 'drag' && state.selected) placeChip(el.dataset.id, state.selected)
      })
    })
    fit()
  }

  function placeChip(id, text) {
    const node = byId[id]
    if (!node || node.topic || !text) return
    nodes.forEach((item) => {
      if (item.placed === text) item.placed = ''
    })
    node.placed = text
    state.selected = ''
    state.marks = {}
    renderAll()
  }

  function speak(text) {
    if (!window.speechSynthesis) return
    window.speechSynthesis.cancel()
    if (!state.voiceOn || !text) return
    const utter = new SpeechSynthesisUtterance(text)
    utter.lang = 'zh-CN'
    window.speechSynthesis.speak(utter)
  }

  function renderTasks() {
    document.getElementById('tasks').innerHTML = tasks.map((task, index) =>
      '<button type="button" data-task="' + task.id + '" class="' + (task.id === state.task ? 'is-on' : '') + '">' + (index + 1) + '. ' + task.label + '</button>'
    ).join('')
    document.querySelectorAll('#tasks button').forEach((button) => {
      button.addEventListener('click', () => {
        const previous = taskKind()
        const nextTask = tasks.find((task) => task.id === button.dataset.task)
        const nextKind = nextTask && nextTask.kind
        state.task = button.dataset.task
        state.step = 0
        state.marks = {}
        if (!(keepsInk(previous) && keepsInk(nextKind))) state.ink = []
        state.revealed = false
        nodes.forEach((node) => { node.placed = '' })
        renderAll()
        if (taskKind() === 'tour' || taskKind() === 'spark') speak(currentBody())
      })
    })
  }

  function currentBody() {
    const steps = activeSteps()
    const step = steps[state.step] || steps[0]
    if (!step) return ''
    return step.body || step.title
  }

  function renderCopy() {
    const steps = activeSteps()
    const step = steps[state.step] || { title: copy.pageTitle, body: '' }
    const total = Math.max(steps.length, 1)
    const kind = taskKind()
    const touring = kind === 'tour' || kind === 'spark'
    const drawing = kind === 'draw' || kind === 'refine'
    const comparing = kind === 'compare'
    document.getElementById('meta').textContent = (page.brief && page.brief.meta) || ''
    const notesEl = document.getElementById('notes')
    const noteText = (page.brief && page.brief.notes) || ''
    if (notesEl) {
      notesEl.textContent = noteText
      notesEl.hidden = !noteText
    }
    document.getElementById('kicker').textContent = drawing
      ? ''
      : touring
        ? (state.step + 1) + ' / ' + total
        : (taskKind() === 'drag' ? copy.dropHint : copy.typeHint)
    document.getElementById('title').textContent = touring ? step.title : (activeTask() ? activeTask().label : copy.pageTitle)
    document.getElementById('body').textContent = (drawing || comparing || touring) ? (step.body || '') : ''
    document.getElementById('voice').textContent = state.voiceOn ? copy.voiceOn : copy.voiceOff
    document.getElementById('replay').textContent = copy.replay
    const prevEl = document.getElementById('prev')
    const nextEl = document.getElementById('next')
    prevEl.textContent = touring ? copy.prev : copy.reset
    nextEl.textContent = kind === 'draw' ? copy.reveal : (touring ? copy.next : copy.check)
    const singleSpark = kind === 'spark' && total < 2
    prevEl.hidden = comparing || singleSpark
    nextEl.hidden = comparing || kind === 'refine' || singleSpark
    const chips = document.getElementById('chips')
    if (taskKind() === 'drag') {
      const used = new Set(nodes.map((node) => node.placed).filter(Boolean))
      const pool = nodes.filter((node) => !node.topic && node.text && !used.has(node.text))
      chips.hidden = false
      chips.innerHTML = pool.map((node) => '<button type="button" class="chip" draggable="true" data-text="' + esc(node.text) + '">' + esc(node.text) + '</button>').join('')
      chips.querySelectorAll('.chip').forEach((chip) => {
        chip.addEventListener('dragstart', (event) => event.dataTransfer.setData('text/plain', chip.dataset.text))
        chip.addEventListener('click', () => { state.selected = chip.dataset.text })
      })
    } else {
      chips.hidden = true
      chips.innerHTML = ''
    }
  }

  function grade() {
    let pending = false
    const marks = {}
    nodes.forEach((node) => {
      if (node.topic) return
      const value = (node.placed || '').trim()
      if (!value) pending = true
      marks[node.id] = value === node.text ? 'ok' : 'bad'
      if (marks[node.id] === 'bad') pending = true
    })
    state.marks = marks
    const status = document.getElementById('status')
    const correctCount = Object.values(marks).filter((mark) => mark === 'ok').length
    const total = Object.keys(marks).length
    status.textContent = feedbackText(pending, correctCount, total)
    status.className = 'status ' + (pending ? 'is-bad' : 'is-ok')
    renderDiagram()
  }

  function feedbackText(pending, correctCount, total) {
    const brief = page.brief
    const kinds = brief && brief.feedback && brief.feedback.length ? brief.feedback : ['instant']
    const parts = []
    if (kinds.indexOf('instant') >= 0) parts.push(pending ? copy.tryAgain : copy.correct)
    if (kinds.indexOf('score') >= 0 && brief) parts.push(brief.scoreLabel + ' ' + correctCount + '/' + total)
    if (kinds.indexOf('level') >= 0 && brief) {
      const ratio = total ? correctCount / total : 0
      parts.push(ratio >= 0.9 ? brief.levelHigh : ratio >= 0.6 ? brief.levelMid : brief.levelLow)
    }
    if (kinds.indexOf('comment') >= 0 && brief) parts.push(pending ? brief.commentBad : brief.commentOk)
    return parts.join(' · ')
  }

  function renderAll() {
    renderTasks()
    renderCopy()
    renderDiagram()
  }

  document.getElementById('voice').addEventListener('click', () => {
    state.voiceOn = !state.voiceOn
    if (!state.voiceOn && window.speechSynthesis) window.speechSynthesis.cancel()
    renderCopy()
  })
  document.getElementById('replay').addEventListener('click', () => speak(currentBody()))
  document.getElementById('prev').addEventListener('click', () => {
    if (taskKind() === 'draw' || taskKind() === 'refine') {
      state.ink = []
      state.revealed = false
      document.getElementById('status').textContent = ''
      renderAll()
      return
    }
    if (taskKind() === 'spark') {
      state.step = Math.max(0, state.step - 1)
      renderAll()
      speak(currentBody())
      return
    }
    if (taskKind() !== 'tour') {
      nodes.forEach((node) => { node.placed = '' })
      state.marks = {}
      document.getElementById('status').textContent = ''
      renderAll()
      return
    }
    state.step = Math.max(0, state.step - 1)
    renderAll()
    speak(currentBody())
  })
  function worldPoint(event) {
    const rect = canvasEl.getBoundingClientRect()
    return {
      x: (event.clientX - rect.left - canvasEl.clientLeft - view.x) / view.scale,
      y: (event.clientY - rect.top - canvasEl.clientTop - view.y) / view.scale
    }
  }
  canvasEl.addEventListener('pointerdown', (event) => {
    if (!canInk()) return
    event.preventDefault()
    canvasEl.setPointerCapture(event.pointerId)
    stroke = [worldPoint(event)]
    state.ink.push(stroke)
    const ink = world.querySelector('.ink')
    if (ink) ink.innerHTML = inkMarkup()
  })
  canvasEl.addEventListener('pointermove', (event) => {
    if (!stroke) return
    stroke.push(worldPoint(event))
    const ink = world.querySelector('.ink')
    if (ink) ink.innerHTML = inkMarkup()
  })
  canvasEl.addEventListener('pointerup', () => { stroke = null })
  canvasEl.addEventListener('pointercancel', () => { stroke = null })

  document.getElementById('next').addEventListener('click', () => {
    if (taskKind() === 'draw') {
      state.revealed = true
      renderAll()
      return
    }
    if (taskKind() === 'spark') {
      state.step = Math.min(activeSteps().length - 1, state.step + 1)
      renderAll()
      speak(currentBody())
      return
    }
    if (taskKind() === 'compare' || taskKind() === 'refine') return
    if (taskKind() !== 'tour') {
      grade()
      return
    }
    state.step = Math.min(activeSteps().length - 1, state.step + 1)
    renderAll()
    speak(currentBody())
  })
  window.addEventListener('resize', fit)
  bounds()
  renderAll()
  if (taskKind() === 'tour' || taskKind() === 'spark') speak(currentBody())
})()
</script>
</body>
</html>`
}
