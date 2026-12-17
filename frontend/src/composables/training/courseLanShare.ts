/**
 * Copy a course file from another teacher on the school LAN.
 * Setup messages go through the class session. The file itself does not.
 * No relay server: if the browsers cannot see each other, the caller uses the internet.
 */
import { eventBus } from '@/composables/core/useEventBus'
import {
  type PackGen,
  coursePack,
  coursePackFile,
  setCoursePackFetcher,
  setCoursePackHaveHook,
  setCoursePackHoldHook,
  setCoursePackShareHook,
} from '@/composables/training/coursePackCache'
import { apiRequestJson } from '@/utils/apiClient'

const CHUNK = 64 * 1024
const BUFFER_HIGH = 1024 * 1024
const WAIT_MS = 180000
const OPEN_MS = 6000

export interface LanContext {
  sessionId: string
  orgId: number
  userId: number
}

interface Signal {
  from: number
  kind: 'offer' | 'answer' | 'ice'
  body: string
}

interface ClaimResult {
  role: 'fetch' | 'wait'
  peers: number[]
}

interface Transfer {
  id: number
  chunks: ArrayBuffer[]
  got: number
  size: number
  type: string
  timer: number
  settled: boolean
  resolve: (blob: Blob) => void
  reject: (error: Error) => void
}

interface PeerLink {
  pc: RTCPeerConnection
  channel: RTCDataChannel | null
  remoteReady: boolean
  ice: RTCIceCandidateInit[]
  opening: Promise<RTCDataChannel> | null
}

let lane: LanContext | null = null
let stopped = true
let haveTimer = 0
let requestSerial = 0
const pendingHave = new Set<string>()
const links = new Map<number, PeerLink>()
const transfers = new Map<number, Transfer>()
const lanes = new Map<number, Promise<unknown>>()
const packWaiters = new Set<(urls: string[] | null) => void>()

function endpoint(name: 'have' | 'claim' | 'signal'): string {
  const current = lane
  if (!current) return ''
  return `/api/training/sessions/${encodeURIComponent(current.sessionId)}/lan-pack/${name}?org_id=${current.orgId}`
}

async function postJson(name: 'have' | 'claim' | 'signal', body: unknown): Promise<void> {
  const url = endpoint(name)
  if (!url) return
  await apiRequestJson(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

function noteHave(key: string): void {
  pendingHave.add(key)
  if (haveTimer || stopped) return
  haveTimer = window.setTimeout(() => {
    haveTimer = 0
    const urls = [...pendingHave]
    pendingHave.clear()
    if (!urls.length || stopped) return
    void postJson('have', { urls }).catch(() => undefined)
  }, 200)
}

async function claimFile(url: string): Promise<ClaimResult> {
  const urlPath = endpoint('claim')
  if (!urlPath) return { role: 'fetch', peers: [] }
  return apiRequestJson<ClaimResult>(urlPath, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  })
}

async function sendSignal(to: number, kind: Signal['kind'], body: string): Promise<void> {
  await postJson('signal', { to, kind, body })
}

function finishTransfer(job: Transfer, blob: Blob | null, error?: Error): void {
  if (job.settled) return
  job.settled = true
  window.clearTimeout(job.timer)
  transfers.delete(job.id)
  if (blob) job.resolve(blob)
  else job.reject(error ?? new Error('lan'))
}

function frameChunk(id: number, payload: ArrayBuffer): ArrayBuffer {
  const bytes = new Uint8Array(4 + payload.byteLength)
  new DataView(bytes.buffer).setUint32(0, id)
  bytes.set(new Uint8Array(payload), 4)
  return bytes.buffer
}

function armTransfer(job: Transfer): void {
  window.clearTimeout(job.timer)
  job.timer = window.setTimeout(() => finishTransfer(job, null), 15000)
}

function noteProgress(job: Transfer): void {
  if (job.size >= 0 && job.got > job.size) {
    finishTransfer(job, null)
    return
  }
  if (job.size >= 0 && job.got === job.size) {
    finishTransfer(job, new Blob(job.chunks, { type: job.type }))
  }
}

function hookChannel(channel: RTCDataChannel): void {
  channel.binaryType = 'arraybuffer'
  channel.onmessage = (event) => onChannelMessage(channel, event.data)
}

function onChannelMessage(channel: RTCDataChannel, data: unknown): void {
  if (data instanceof ArrayBuffer) {
    if (data.byteLength < 4) return
    const id = new DataView(data).getUint32(0)
    const job = transfers.get(id)
    if (!job) return
    const payload = data.slice(4)
    job.chunks.push(payload)
    job.got += payload.byteLength
    armTransfer(job)
    noteProgress(job)
    return
  }
  if (typeof data !== 'string') return
  let message: { t?: string; id?: number; url?: string; size?: number; type?: string }
  try {
    message = JSON.parse(data) as typeof message
  } catch {
    return
  }
  if (message.t === 'get' && message.url && message.id) {
    void serveFile(channel, message.id, message.url)
    return
  }
  const job = typeof message.id === 'number' ? transfers.get(message.id) : undefined
  if (!job) return
  if (message.t === 'miss') finishTransfer(job, null)
  if (message.t === 'start') {
    job.size = message.size ?? 0
    job.type = message.type || 'application/octet-stream'
    armTransfer(job)
    noteProgress(job)
  }
  if (message.t === 'end') {
    if (job.size >= 0 && job.got === job.size) noteProgress(job)
    else finishTransfer(job, null)
  }
}

function waitForSendRoom(channel: RTCDataChannel): Promise<void> {
  if (channel.readyState !== 'open') return Promise.reject(new Error('lan'))
  if (channel.bufferedAmount <= BUFFER_HIGH) return Promise.resolve()
  channel.bufferedAmountLowThreshold = BUFFER_HIGH
  return new Promise((resolve, reject) => {
    let timer = 0
    const done = (ok: boolean): void => {
      window.clearTimeout(timer)
      channel.onbufferedamountlow = null
      if (ok) resolve()
      else reject(new Error('lan'))
    }
    timer = window.setTimeout(() => done(false), 15000)
    channel.onbufferedamountlow = () => done(true)
  })
}

async function serveFile(channel: RTCDataChannel, id: number, url: string): Promise<void> {
  const blob = coursePackFile(url)
  if (!blob || channel.readyState !== 'open') {
    if (channel.readyState === 'open') channel.send(JSON.stringify({ t: 'miss', id }))
    return
  }
  channel.send(
    JSON.stringify({
      t: 'start',
      id,
      size: blob.size,
      type: blob.type || 'application/octet-stream',
    })
  )
  let offset = 0
  while (offset < blob.size) {
    await waitForSendRoom(channel)
    if (channel.readyState !== 'open') return
    const payload = await blob.slice(offset, offset + CHUNK).arrayBuffer()
    if (!payload.byteLength) return
    channel.send(frameChunk(id, payload))
    offset += payload.byteLength
  }
  if (channel.readyState === 'open') channel.send(JSON.stringify({ t: 'end', id }))
}

function makeLink(peerId: number, pc: RTCPeerConnection): PeerLink {
  const link: PeerLink = { pc, channel: null, remoteReady: false, ice: [], opening: null }
  pc.onicecandidate = (event) => {
    if (event.candidate) void sendSignal(peerId, 'ice', JSON.stringify(event.candidate.toJSON()))
  }
  return link
}

async function flushIce(link: PeerLink): Promise<void> {
  const queued = link.ice.splice(0)
  for (const ice of queued) {
    try {
      await link.pc.addIceCandidate(ice)
    } catch {
      // A late candidate from a replaced connection can be ignored.
    }
  }
}

async function acceptOffer(from: number, body: string): Promise<void> {
  const current = links.get(from)
  const mine = lane?.userId ?? 0
  if (current?.channel?.readyState === 'open') return
  if (current?.opening && mine < from) return
  current?.pc.close()
  const pc = new RTCPeerConnection({ iceServers: [] })
  const link = makeLink(from, pc)
  links.set(from, link)
  pc.ondatachannel = (event) => {
    link.channel = event.channel
    hookChannel(event.channel)
  }
  let description: RTCSessionDescriptionInit
  try {
    description = JSON.parse(body) as RTCSessionDescriptionInit
  } catch {
    return
  }
  await pc.setRemoteDescription(description)
  link.remoteReady = true
  await flushIce(link)
  const answer = await pc.createAnswer()
  await pc.setLocalDescription(answer)
  if (pc.localDescription) await sendSignal(from, 'answer', JSON.stringify(pc.localDescription))
}

function openChannel(peerId: number): Promise<RTCDataChannel> {
  const existing = links.get(peerId)
  if (existing?.channel?.readyState === 'open') return Promise.resolve(existing.channel)
  if (existing?.opening) return existing.opening
  existing?.pc.close()
  const pc = new RTCPeerConnection({ iceServers: [] })
  const link = makeLink(peerId, pc)
  const opening = new Promise<RTCDataChannel>((resolve, reject) => {
    let timer = 0
    const finish = (ok: boolean): void => {
      window.clearTimeout(timer)
      if (ok && link.channel?.readyState === 'open') resolve(link.channel)
      else reject(new Error('lan'))
    }
    timer = window.setTimeout(() => finish(false), OPEN_MS)
    pc.oniceconnectionstatechange = () => {
      if (pc.iceConnectionState === 'failed') finish(false)
    }
    pc.ondatachannel = (event) => {
      link.channel = event.channel
      hookChannel(event.channel)
      if (event.channel.readyState === 'open') finish(true)
      else event.channel.onopen = () => finish(true)
    }
    const channel = pc.createDataChannel('pack')
    link.channel = channel
    hookChannel(channel)
    channel.onopen = () => finish(true)
  })
  link.opening = opening
  links.set(peerId, link)
  void opening.finally(() => {
    const current = links.get(peerId)
    if (current?.opening === opening) current.opening = null
  })
  void pc
    .createOffer()
    .then(async (offer) => {
      await pc.setLocalDescription(offer)
      if (pc.localDescription)
        await sendSignal(peerId, 'offer', JSON.stringify(pc.localDescription))
    })
    .catch(() => undefined)
  return opening
}

function requestOnce(peerId: number, url: string): Promise<Blob> {
  const id = ++requestSerial
  return openChannel(peerId).then(
    (channel) =>
      new Promise<Blob>((resolve, reject) => {
        const job: Transfer = {
          id,
          chunks: [],
          got: 0,
          size: -1,
          type: 'application/octet-stream',
          timer: 0,
          settled: false,
          resolve,
          reject,
        }
        armTransfer(job)
        transfers.set(id, job)
        channel.send(JSON.stringify({ t: 'get', id, url }))
      })
  )
}

function requestFromPeer(peerId: number, url: string): Promise<Blob> {
  const previous = lanes.get(peerId) ?? Promise.resolve()
  const run = previous.catch(() => undefined).then(() => requestOnce(peerId, url))
  lanes.set(peerId, run)
  return run
}

async function applySignal(message: Signal): Promise<void> {
  const from = Number(message.from)
  if (!from) return
  if (message.kind === 'offer') {
    await acceptOffer(from, message.body)
    return
  }
  const link = links.get(from)
  if (!link) return
  if (message.kind === 'answer') {
    if (link.remoteReady) return
    try {
      await link.pc.setRemoteDescription(JSON.parse(message.body) as RTCSessionDescriptionInit)
      link.remoteReady = true
      await flushIce(link)
    } catch {
      link.pc.close()
    }
    return
  }
  try {
    const ice = JSON.parse(message.body) as RTCIceCandidateInit
    if (!link.remoteReady) link.ice.push(ice)
    else await link.pc.addIceCandidate(ice)
  } catch {
    // Ignore a candidate that arrived for a closed connection.
  }
}

function releasePackWaiters(): void {
  const waiting = [...packWaiters]
  packWaiters.clear()
  for (const wake of waiting) wake(null)
}

function onPackReady(payload: { urls: string[]; sessionId: string }): void {
  if (stopped || !lane) return
  if (payload.sessionId && payload.sessionId !== lane.sessionId) return
  for (const wake of [...packWaiters]) wake(payload.urls)
}

function onLanSignal(message: Signal & { sessionId: string }): void {
  if (stopped || !lane) return
  if (message.sessionId && message.sessionId !== lane.sessionId) return
  void applySignal(message)
}

function waitForPack(url: string, ms: number): Promise<boolean> {
  return new Promise((resolve) => {
    let settled = false
    const finish = (ready: boolean): void => {
      if (settled) return
      settled = true
      window.clearTimeout(timer)
      packWaiters.delete(wake)
      resolve(ready)
    }
    const wake = (urls: string[] | null): void => {
      if (urls === null) {
        finish(false)
        return
      }
      if (!urls.includes(url)) return
      finish(true)
    }
    const timer = window.setTimeout(() => finish(false), ms)
    packWaiters.add(wake)
  })
}

function sseRecord(event: Event): Record<string, unknown> | null {
  const raw = (event as MessageEvent).data
  if (typeof raw !== 'string' || !raw) return null
  try {
    const parsed = JSON.parse(raw) as unknown
    if (!parsed || typeof parsed !== 'object') return null
    return parsed as Record<string, unknown>
  } catch {
    return null
  }
}

export function bindTrainingLanEvents(source: EventSource): void {
  source.addEventListener('lan', (event) => {
    const data = sseRecord(event)
    const kind = data?.kind
    if (!data || (kind !== 'offer' && kind !== 'answer' && kind !== 'ice')) return
    eventBus.emit('training:lan_signal', {
      from: Number(data.from) || 0,
      kind,
      body: typeof data.body === 'string' ? data.body : '',
      sessionId: typeof data.session_id === 'string' ? data.session_id : '',
    })
  })
  source.addEventListener('pack', (event) => {
    const data = sseRecord(event)
    if (!data || !Array.isArray(data.urls)) return
    const urls = data.urls.filter((item): item is string => typeof item === 'string')
    eventBus.emit('training:pack_ready', {
      urls,
      sessionId: typeof data.session_id === 'string' ? data.session_id : '',
    })
  })
}

async function copyFromClass(key: string, genOk: PackGen): Promise<Blob | null> {
  const skipped = new Set<number>()
  const deadline = Date.now() + WAIT_MS
  while (genOk() && !stopped && Date.now() < deadline) {
    const claim = await claimFile(key)
    if (!genOk() || claim.role === 'fetch') return null
    const mine = lane?.userId ?? 0
    const peers = claim.peers.filter((id) => id > 0 && id !== mine)
    const peer = peers.find((id) => !skipped.has(id))
    if (!peer) {
      if (peers.length) return null
      const left = deadline - Date.now()
      if (left <= 0) return null
      await waitForPack(key, Math.min(left, 60000))
      continue
    }
    try {
      const blob = await requestFromPeer(peer, key)
      coursePack.viaLan = true
      return blob
    } catch {
      skipped.add(peer)
    }
  }
  return null
}

async function lanOrInternet(key: string, genOk: PackGen): Promise<Blob | null> {
  if (!lane || typeof RTCPeerConnection === 'undefined') return null
  try {
    return await copyFromClass(key, genOk)
  } catch {
    return null
  }
}

export function startCourseLan(context: LanContext): void {
  stopCourseLan()
  lane = context
  stopped = false
  setCoursePackFetcher(lanOrInternet)
  setCoursePackHaveHook(noteHave)
  setCoursePackShareHook(async (urls) => {
    await postJson('have', { urls })
  })
  setCoursePackHoldHook((key) => {
    void claimFile(key).catch(() => undefined)
  })
  eventBus.on('training:lan_signal', onLanSignal)
  eventBus.on('training:pack_ready', onPackReady)
}

export function stopCourseLan(): void {
  stopped = true
  lane = null
  window.clearTimeout(haveTimer)
  haveTimer = 0
  pendingHave.clear()
  releasePackWaiters()
  eventBus.off('training:lan_signal', onLanSignal)
  eventBus.off('training:pack_ready', onPackReady)
  setCoursePackFetcher(null)
  setCoursePackHaveHook(null)
  setCoursePackShareHook(null)
  setCoursePackHoldHook(null)
  for (const job of transfers.values()) finishTransfer(job, null)
  for (const link of links.values()) link.pc.close()
  links.clear()
  lanes.clear()
}
