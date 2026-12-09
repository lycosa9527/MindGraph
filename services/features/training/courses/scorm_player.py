"""Static SCORM 1.2 player. It reads course.json beside itself and never calls MindGraph."""

from __future__ import annotations

PLAYER_HTML = """<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Course</title>
<style>
  html, body { margin: 0; height: 100%; background: #f5f5f4; color: #1c1917;
    font: 16px/1.45 system-ui, sans-serif; }
  body { display: flex; flex-direction: column; min-height: 100%; }
  header, footer { padding: 0.7rem 1rem; background: #fff; border-color: #e7e5e4; }
  header { border-bottom: 1px solid #e7e5e4; font-weight: 650; }
  main { flex: 1; display: flex; flex-direction: column; align-items: center;
    justify-content: center; gap: 0.8rem; padding: 1rem; }
  img, video { max-width: min(960px, 100%); max-height: 62vh; background: #fff;
    border: 1px solid #e7e5e4; }
  iframe { width: min(960px, 100%); height: 62vh; background: #fff; border: 1px solid #e7e5e4; }
  #caption, #plain { margin: 0; max-width: 40rem; text-align: center; }
  #topics { display: flex; flex-wrap: wrap; gap: 0.4rem; margin: 0; padding: 0; list-style: none; }
  #topics button { border: 1px solid #e7e5e4; background: #fff; border-radius: 999px;
    padding: 0.25rem 0.7rem; cursor: pointer; }
  #topics button.is-on { border-color: #2563eb; color: #1d4ed8; }
  footer { display: flex; align-items: center; justify-content: center; gap: 0.8rem;
    border-top: 1px solid #e7e5e4; }
  button { border: 0; background: #1c1917; color: #fff; border-radius: 8px;
    padding: 0.4rem 0.8rem; cursor: pointer; }
  button:disabled { background: #d6d3d1; cursor: default; }
</style>
</head>
<body>
<header id="title">Course</header>
<main>
  <img id="pic" alt="" hidden/>
  <video id="clip" controls playsinline hidden></video>
  <iframe id="doc" title="" hidden></iframe>
  <p id="plain"></p>
  <p id="caption"></p>
  <ol id="topics"></ol>
</main>
<footer>
  <button type="button" id="prev">Prev</button>
  <span id="count"></span>
  <button type="button" id="next">Next</button>
</footer>
<audio id="audio"></audio>
<script>
var course = null
var index = 0
var api = null

function findApi(win) {
  var guard = 0
  while (win && guard < 12) {
    if (win.API) return win.API
    if (!win.parent || win.parent === win) return null
    win = win.parent
    guard += 1
  }
  return null
}

function scorm(name, value) {
  if (!api) return ''
  if (value === undefined) return api.LMSGetValue(name) || ''
  api.LMSSetValue(name, value)
  return ''
}

function fileRow(id) {
  if (!id || !course.pack || !course.pack.files) return null
  var row = course.pack.files[id]
  return row && row.path ? row : null
}

function fileOf(id) {
  var row = fileRow(id)
  return row ? row.path : ''
}

function place(node, src) {
  if (src) {
    node.hidden = false
    node.src = src
  } else {
    node.hidden = true
    node.removeAttribute('src')
  }
}

function playSteps() {
  var steps = course.steps || []
  var listed = course.pack && course.pack.play
  if (!listed) return steps.map(function (_, at) { return at })
  return listed.filter(function (at) { return steps[at] })
}

function show() {
  var order = playSteps()
  var step = course.steps[order[index]] || {}
  var media = fileRow(step.asset_id)
  var mime = media && media.mime ? media.mime : ''
  var clipSrc = mime.indexOf('video/') === 0 ? media.path : ''
  var docSrc = mime === 'application/pdf' ? media.path : ''
  var src = ''
  if (!clipSrc && !docSrc) {
    var background = step.background || {}
    src = fileOf(step.thumb_id) || fileOf(step.asset_id) || fileOf(background.asset_id)
  }
  var clip = document.getElementById('clip')
  clip.pause()
  place(clip, clipSrc)
  place(document.getElementById('doc'), docSrc)
  place(document.getElementById('pic'), src)
  var shown = src || clipSrc || docSrc
  var line = step.voice_line || step.glasses_line || ''
  document.getElementById('caption').textContent = line
  var plain = step.diagram_type || step.type || ''
  document.getElementById('plain').textContent = shown ? '' : plain
  var topics = document.getElementById('topics')
  topics.textContent = ''
  ;(step.topic_options || []).forEach(function (option) {
    var item = document.createElement('li')
    var button = document.createElement('button')
    button.type = 'button'
    button.textContent = option.label || ''
    button.addEventListener('click', function () {
      Array.prototype.forEach.call(topics.querySelectorAll('button'), function (node) {
        node.classList.remove('is-on')
      })
      button.classList.add('is-on')
    })
    item.appendChild(button)
    topics.appendChild(item)
  })
  var sound = fileOf(step.voice_asset_id) || fileOf(step.glasses_voice_asset_id)
  var audio = document.getElementById('audio')
  if (sound) {
    audio.src = sound
    audio.play().catch(function () {})
  } else {
    audio.removeAttribute('src')
  }
  document.getElementById('count').textContent = (index + 1) + ' / ' + order.length
  document.getElementById('prev').disabled = index <= 0
  document.getElementById('next').disabled = index >= order.length - 1
  var done = order.length > 0 && index >= order.length - 1
  scorm('cmi.core.lesson_location', String(index))
  scorm('cmi.core.lesson_status', done ? 'completed' : 'incomplete')
  if (api) api.LMSCommit('')
}

function move(delta) {
  var order = playSteps()
  var next = index + delta
  if (next < 0 || next >= order.length) return
  index = next
  show()
}

fetch('course.json').then(function (response) { return response.json() }).then(function (body) {
  course = body
  var title = (body.title_i18n && (body.title_i18n.zh || body.title_i18n.en)) || 'Course'
  document.getElementById('title').textContent = title
  document.title = title
  api = findApi(window)
  if (api) {
    api.LMSInitialize('')
    var saved = parseInt(scorm('cmi.core.lesson_location'), 10)
    if (!isNaN(saved)) index = saved
  }
  var order = playSteps()
  if (index < 0 || index >= order.length) index = 0
  if (!order.length) {
    document.getElementById('plain').textContent = title
    document.getElementById('count').textContent = '0 / 0'
    document.getElementById('prev').disabled = true
    document.getElementById('next').disabled = true
    return
  }
  show()
})

document.getElementById('prev').addEventListener('click', function () { move(-1) })
document.getElementById('next').addEventListener('click', function () { move(1) })
window.addEventListener('pagehide', function () {
  if (!api) return
  api.LMSCommit('')
  api.LMSFinish('')
})
</script>
</body>
</html>
"""
