/**
 * Diagram library for the teacher handout. One IndexedDB database in this
 * browser profile. The HTML file itself does not contain the diagrams.
 * Canvas-only pages use a storage id so two shared files do not mix history.
 */
import { readTeacherBootPage } from './bootPage'

const DB_NAME = 'mindgraph-teacher'
const DB_VERSION = 1
const DIAGRAMS = 'diagrams'
const FOLDERS = 'folders'

export interface TeacherDiagramRecord {
  id: string
  title: string
  diagram_type: string
  spec: Record<string, unknown>
  language: string
  thumbnail: string | null
  is_pinned: boolean
  folder_id: string | null
  source_channel: string | null
  created_at: string
  updated_at: string
}

export interface TeacherFolderRecord {
  id: string
  name: string
  style?: string
  sort_order: number
  created_at: string
  updated_at: string
}

let opening: Promise<IDBDatabase> | null = null

function requestToPromise<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error ?? new Error('IndexedDB request failed'))
  })
}

function transactionDone(tx: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve()
    tx.onabort = () => reject(tx.error ?? new Error('IndexedDB transaction aborted'))
    tx.onerror = () => reject(tx.error ?? new Error('IndexedDB transaction failed'))
  })
}

function teacherDbName(): string {
  const storageId = readTeacherBootPage()?.storageId
  return storageId ? `${DB_NAME}-${storageId}` : DB_NAME
}

function openDb(): Promise<IDBDatabase> {
  if (opening) {
    return opening
  }
  opening = new Promise((resolve, reject) => {
    const request = indexedDB.open(teacherDbName(), DB_VERSION)
    request.onupgradeneeded = () => {
      const db = request.result
      if (!db.objectStoreNames.contains(DIAGRAMS)) {
        db.createObjectStore(DIAGRAMS, { keyPath: 'id' })
      }
      if (!db.objectStoreNames.contains(FOLDERS)) {
        db.createObjectStore(FOLDERS, { keyPath: 'id' })
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => {
      opening = null
      reject(request.error ?? new Error('IndexedDB open failed'))
    }
  })
  return opening
}

export async function listDiagramRecords(): Promise<TeacherDiagramRecord[]> {
  const db = await openDb()
  const tx = db.transaction(DIAGRAMS, 'readonly')
  const rows = await requestToPromise(tx.objectStore(DIAGRAMS).getAll())
  await transactionDone(tx)
  return rows as TeacherDiagramRecord[]
}

export async function getDiagramRecord(id: string): Promise<TeacherDiagramRecord | null> {
  const db = await openDb()
  const tx = db.transaction(DIAGRAMS, 'readonly')
  const row = await requestToPromise(tx.objectStore(DIAGRAMS).get(id))
  await transactionDone(tx)
  return (row as TeacherDiagramRecord | undefined) ?? null
}

export async function putDiagramRecord(record: TeacherDiagramRecord): Promise<void> {
  const db = await openDb()
  const tx = db.transaction(DIAGRAMS, 'readwrite')
  tx.objectStore(DIAGRAMS).put(record)
  await transactionDone(tx)
}

export async function deleteDiagramRecord(id: string): Promise<boolean> {
  const existing = await getDiagramRecord(id)
  if (!existing) {
    return false
  }
  const db = await openDb()
  const tx = db.transaction(DIAGRAMS, 'readwrite')
  tx.objectStore(DIAGRAMS).delete(id)
  await transactionDone(tx)
  return true
}

export async function listFolderRecords(): Promise<TeacherFolderRecord[]> {
  const db = await openDb()
  const tx = db.transaction(FOLDERS, 'readonly')
  const rows = await requestToPromise(tx.objectStore(FOLDERS).getAll())
  await transactionDone(tx)
  return (rows as TeacherFolderRecord[]).sort(
    (a, b) => a.sort_order - b.sort_order || a.name.localeCompare(b.name)
  )
}

export async function putFolderRecord(record: TeacherFolderRecord): Promise<void> {
  const db = await openDb()
  const tx = db.transaction(FOLDERS, 'readwrite')
  tx.objectStore(FOLDERS).put(record)
  await transactionDone(tx)
}

export async function deleteFolderRecord(id: string): Promise<boolean> {
  const db = await openDb()
  const tx = db.transaction([FOLDERS, DIAGRAMS], 'readwrite')
  const folders = tx.objectStore(FOLDERS)
  const existing = await requestToPromise(folders.get(id))
  if (!existing) {
    await transactionDone(tx)
    return false
  }
  folders.delete(id)
  const diagrams = tx.objectStore(DIAGRAMS)
  const rows = (await requestToPromise(diagrams.getAll())) as TeacherDiagramRecord[]
  for (const row of rows) {
    if (row.folder_id === id) {
      diagrams.put({ ...row, folder_id: null, updated_at: new Date().toISOString() })
    }
  }
  await transactionDone(tx)
  return true
}
