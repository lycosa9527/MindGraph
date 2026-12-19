/**
 * Answers the diagram library routes the gallery and canvas already call.
 * Every other `/api` request stays unanswered so the handout cannot reach a server.
 */
import {
  type TeacherDiagramRecord,
  type TeacherFolderRecord,
  deleteDiagramRecord,
  deleteFolderRecord,
  getDiagramRecord,
  listDiagramRecords,
  listFolderRecords,
  putDiagramRecord,
  putFolderRecord,
} from './diagramDb'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function requestUrl(input: string): URL {
  if (input.startsWith('http://') || input.startsWith('https://')) {
    return new URL(input)
  }
  return new URL(input, 'http://teacher.local')
}

async function readJson(init?: RequestInit): Promise<Record<string, unknown>> {
  const body = init?.body
  if (typeof body !== 'string' || !body.trim()) {
    return {}
  }
  const parsed = JSON.parse(body) as unknown
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    return {}
  }
  return parsed as Record<string, unknown>
}

function nowIso(): string {
  return new Date().toISOString()
}

function newId(): string {
  return crypto.randomUUID()
}

function sortDiagrams(rows: TeacherDiagramRecord[]): TeacherDiagramRecord[] {
  return [...rows].sort((a, b) => {
    if (a.is_pinned !== b.is_pinned) {
      return a.is_pinned ? -1 : 1
    }
    return Date.parse(b.updated_at) - Date.parse(a.updated_at)
  })
}

function listItem(row: TeacherDiagramRecord) {
  return {
    id: row.id,
    title: row.title,
    diagram_type: row.diagram_type,
    thumbnail: row.thumbnail,
    updated_at: row.updated_at,
    is_pinned: row.is_pinned,
    folder_id: row.folder_id,
    source_channel: row.source_channel,
    workshop_active: false,
    shared: false,
    share_role: 'owner' as const,
  }
}

function fullItem(row: TeacherDiagramRecord) {
  return {
    ...listItem(row),
    spec: row.spec,
    language: row.language,
    created_at: row.created_at,
  }
}

function folderItem(folder: TeacherFolderRecord, diagrams: TeacherDiagramRecord[]) {
  const style =
    folder.style === 'orange' ||
    folder.style === 'green' ||
    folder.style === 'purple' ||
    folder.style === 'teal'
      ? folder.style
      : 'blue'
  return {
    id: folder.id,
    name: folder.name,
    style,
    sort_order: folder.sort_order,
    diagram_count: diagrams.filter((row) => row.folder_id === folder.id).length,
    created_at: folder.created_at,
    updated_at: folder.updated_at,
  }
}

async function listDiagrams(url: URL): Promise<Response> {
  const page = Math.max(1, Number(url.searchParams.get('page') || '1') || 1)
  const pageSize = Math.max(1, Number(url.searchParams.get('page_size') || '50') || 50)
  const sorted = sortDiagrams(await listDiagramRecords())
  const start = (page - 1) * pageSize
  const slice = sorted.slice(start, start + pageSize)
  return jsonResponse({
    diagrams: slice.map(listItem),
    total: sorted.length,
    page,
    page_size: pageSize,
    has_more: start + slice.length < sorted.length,
    max_diagrams: 0,
  })
}

async function createDiagram(init?: RequestInit): Promise<Response> {
  const payload = await readJson(init)
  const title = typeof payload.title === 'string' ? payload.title.trim() : ''
  const diagramType = typeof payload.diagram_type === 'string' ? payload.diagram_type : ''
  const spec = payload.spec
  if (!title || !diagramType || !spec || typeof spec !== 'object' || Array.isArray(spec)) {
    return jsonResponse({ detail: 'Invalid diagram' }, 400)
  }
  const stamp = nowIso()
  const record: TeacherDiagramRecord = {
    id: newId(),
    title,
    diagram_type: diagramType,
    spec: spec as Record<string, unknown>,
    language: typeof payload.language === 'string' ? payload.language : 'zh',
    thumbnail: typeof payload.thumbnail === 'string' ? payload.thumbnail : null,
    is_pinned: false,
    folder_id: null,
    source_channel: typeof payload.source_channel === 'string' ? payload.source_channel : null,
    created_at: stamp,
    updated_at: stamp,
  }
  await putDiagramRecord(record)
  return jsonResponse(fullItem(record))
}

async function updateDiagram(id: string, init?: RequestInit): Promise<Response> {
  const current = await getDiagramRecord(id)
  if (!current) {
    return jsonResponse({ detail: 'Not found' }, 404)
  }
  const payload = await readJson(init)
  const next: TeacherDiagramRecord = {
    ...current,
    title:
      typeof payload.title === 'string' && payload.title.trim()
        ? payload.title.trim()
        : current.title,
    spec:
      payload.spec && typeof payload.spec === 'object' && !Array.isArray(payload.spec)
        ? (payload.spec as Record<string, unknown>)
        : current.spec,
    thumbnail: typeof payload.thumbnail === 'string' ? payload.thumbnail : current.thumbnail,
    updated_at: nowIso(),
  }
  await putDiagramRecord(next)
  return jsonResponse(fullItem(next))
}

async function duplicateDiagram(id: string): Promise<Response> {
  const current = await getDiagramRecord(id)
  if (!current) {
    return jsonResponse({ detail: 'Not found' }, 404)
  }
  const stamp = nowIso()
  const copy: TeacherDiagramRecord = {
    ...current,
    id: newId(),
    title: `${current.title} 副本`,
    is_pinned: false,
    folder_id: current.folder_id,
    created_at: stamp,
    updated_at: stamp,
    spec: structuredClone(current.spec),
  }
  await putDiagramRecord(copy)
  return jsonResponse(fullItem(copy))
}

async function pinDiagram(id: string, url: URL): Promise<Response> {
  const current = await getDiagramRecord(id)
  if (!current) {
    return jsonResponse({ detail: 'Not found' }, 404)
  }
  const pinned = url.searchParams.get('pinned') === 'true'
  await putDiagramRecord({ ...current, is_pinned: pinned, updated_at: nowIso() })
  return jsonResponse({ ok: true })
}

async function moveDiagram(id: string, init?: RequestInit): Promise<Response> {
  const current = await getDiagramRecord(id)
  if (!current) {
    return jsonResponse({ detail: 'Not found' }, 404)
  }
  const payload = await readJson(init)
  const folderId = typeof payload.folder_id === 'string' ? payload.folder_id : null
  if (folderId) {
    const folders = await listFolderRecords()
    if (!folders.some((folder) => folder.id === folderId)) {
      return jsonResponse({ detail: 'Folder not found' }, 404)
    }
  }
  await putDiagramRecord({ ...current, folder_id: folderId, updated_at: nowIso() })
  return jsonResponse({ ok: true })
}

async function listFolders(): Promise<Response> {
  const [folders, diagrams] = await Promise.all([listFolderRecords(), listDiagramRecords()])
  return jsonResponse({ folders: folders.map((folder) => folderItem(folder, diagrams)) })
}

async function createFolder(init?: RequestInit): Promise<Response> {
  const payload = await readJson(init)
  const name = typeof payload.name === 'string' ? payload.name.trim() : ''
  if (!name) {
    return jsonResponse({ detail: 'Folder name required' }, 400)
  }
  const folders = await listFolderRecords()
  const stamp = nowIso()
  const style =
    payload.style === 'orange' ||
    payload.style === 'green' ||
    payload.style === 'purple' ||
    payload.style === 'teal'
      ? payload.style
      : 'blue'
  const record: TeacherFolderRecord = {
    id: newId(),
    name,
    style,
    sort_order: folders.reduce((max, folder) => Math.max(max, folder.sort_order), 0) + 1,
    created_at: stamp,
    updated_at: stamp,
  }
  await putFolderRecord(record)
  return jsonResponse(folderItem(record, []))
}

async function renameFolder(id: string, init?: RequestInit): Promise<Response> {
  const folders = await listFolderRecords()
  const current = folders.find((folder) => folder.id === id)
  if (!current) {
    return jsonResponse({ detail: 'Not found' }, 404)
  }
  const payload = await readJson(init)
  const name = typeof payload.name === 'string' ? payload.name.trim() : ''
  const style =
    payload.style === 'orange' ||
    payload.style === 'green' ||
    payload.style === 'purple' ||
    payload.style === 'teal' ||
    payload.style === 'blue'
      ? payload.style
      : ''
  if (!name && !style) {
    return jsonResponse({ detail: 'Folder name or style required' }, 400)
  }
  const next = {
    ...current,
    name: name || current.name,
    style: style || current.style || 'blue',
    updated_at: nowIso(),
  }
  await putFolderRecord(next)
  return jsonResponse(folderItem(next, await listDiagramRecords()))
}

export async function handleTeacherLocalApi(
  input: string,
  init?: RequestInit
): Promise<Response | null> {
  const url = requestUrl(input)
  const method = (init?.method || 'GET').toUpperCase()
  const parts = url.pathname.split('/').filter(Boolean)
  if (parts[0] !== 'api') {
    return null
  }

  if (parts[1] === 'diagram-folders' && parts.length === 2) {
    if (method === 'GET') return listFolders()
    if (method === 'POST') return createFolder(init)
  }
  if (parts[1] === 'diagram-folders' && parts.length === 3 && parts[2]) {
    if (method === 'PATCH') return renameFolder(parts[2], init)
    if (method === 'DELETE') {
      const removed = await deleteFolderRecord(parts[2])
      return removed ? jsonResponse({ ok: true }) : jsonResponse({ detail: 'Not found' }, 404)
    }
  }

  if (parts[1] === 'diagrams' && parts.length === 2) {
    if (method === 'GET') return listDiagrams(url)
    if (method === 'POST') return createDiagram(init)
  }
  if (parts[1] === 'diagrams' && parts.length === 3 && parts[2]) {
    const id = parts[2]
    if (method === 'GET') {
      const row = await getDiagramRecord(id)
      return row ? jsonResponse(fullItem(row)) : jsonResponse({ detail: 'Not found' }, 404)
    }
    if (method === 'PUT') return updateDiagram(id, init)
    if (method === 'DELETE') {
      const removed = await deleteDiagramRecord(id)
      return removed ? jsonResponse({ ok: true }) : jsonResponse({ detail: 'Not found' }, 404)
    }
  }
  if (parts[1] === 'diagrams' && parts.length === 4 && parts[2] && parts[3]) {
    const id = parts[2]
    if (parts[3] === 'duplicate' && method === 'POST') return duplicateDiagram(id)
    if (parts[3] === 'pin' && method === 'POST') return pinDiagram(id, url)
    if (parts[3] === 'folder' && method === 'POST') return moveDiagram(id, init)
  }
  return null
}
