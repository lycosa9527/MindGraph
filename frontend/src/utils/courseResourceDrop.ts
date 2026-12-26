/**
 * Read a dropped zip, HTML file, or HTML package folder for library upload.
 */
import type { CoursePackEntry } from '@/utils/courseResourceFolderPack'

function readFileEntry(entry: FileSystemFileEntry): Promise<File> {
  return new Promise((resolve, reject) => {
    entry.file(resolve, reject)
  })
}

function readDirectoryEntries(reader: FileSystemDirectoryReader): Promise<FileSystemEntry[]> {
  return new Promise((resolve, reject) => {
    reader.readEntries(resolve, reject)
  })
}

async function walkEntry(entry: FileSystemEntry, out: CoursePackEntry[]): Promise<void> {
  if (entry.isFile) {
    const file = await readFileEntry(entry as FileSystemFileEntry)
    const path = (entry.fullPath || file.name).replace(/^\/+/, '')
    out.push({ path, blob: file })
    return
  }
  if (!entry.isDirectory) {
    return
  }
  const reader = (entry as FileSystemDirectoryEntry).createReader()
  let batch = await readDirectoryEntries(reader)
  while (batch.length > 0) {
    for (const child of batch) {
      await walkEntry(child, out)
    }
    batch = await readDirectoryEntries(reader)
  }
}

export async function coursePackEntriesFromDrop(event: DragEvent): Promise<CoursePackEntry[]> {
  const transfer = event.dataTransfer
  if (!transfer) {
    return []
  }
  const items = Array.from(transfer.items ?? [])
  const entries = items
    .map((item) => item.webkitGetAsEntry?.() ?? null)
    .filter((entry): entry is FileSystemEntry => entry !== null)
  if (entries.length > 0) {
    const collected: CoursePackEntry[] = []
    for (const entry of entries) {
      await walkEntry(entry, collected)
    }
    return collected
  }
  return Array.from(transfer.files ?? []).map((file) => ({
    path: file.webkitRelativePath || file.name,
    blob: file,
  }))
}
