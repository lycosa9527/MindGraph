/**
 * Pack a teacher-selected course folder into the zip the library upload API already accepts.
 */
import { zipSync } from 'fflate'

export const COURSE_FOLDER_MAX_FILES = 400
export const COURSE_FOLDER_MAX_UNPACKED_BYTES = 80 * 1024 * 1024
export const COURSE_FOLDER_MAX_ZIP_BYTES = 50 * 1024 * 1024

const ALLOWED_COURSE_SUFFIXES = new Set([
  '.html',
  '.htm',
  '.css',
  '.js',
  '.mjs',
  '.json',
  '.map',
  '.txt',
  '.csv',
  '.png',
  '.jpg',
  '.jpeg',
  '.gif',
  '.webp',
  '.svg',
  '.ico',
  '.woff',
  '.woff2',
  '.ttf',
  '.mp3',
  '.mp4',
  '.webm',
  '.wasm',
  '.sqlite',
  '.db',
])

const BLOCKED_COURSE_SUFFIXES = new Set([
  '.exe',
  '.dll',
  '.bat',
  '.cmd',
  '.sh',
  '.bash',
  '.ps1',
  '.php',
  '.py',
  '.rb',
  '.pl',
  '.cgi',
  '.asp',
  '.aspx',
  '.jsp',
  '.jar',
  '.apk',
  '.msi',
  '.com',
  '.scr',
  '.vbs',
  '.wsf',
  '.hta',
  '.zip',
])

const JUNK_FILE_NAMES = new Set(['.ds_store', 'thumbs.db', 'desktop.ini'])

export class CourseFolderPackError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'CourseFolderPackError'
  }
}

export interface PackedCourseFolder {
  file: File
  title: string
}

export interface CoursePackEntry {
  path: string
  blob: Blob
}

export interface PreparedCourseUpload {
  file: File
  title?: string
}

function normalizeCoursePath(path: string): string {
  return path.replace(/\\/g, '/').replace(/^\/+/, '')
}

function relativePathOf(file: File): string {
  return normalizeCoursePath(file.webkitRelativePath || file.name)
}

export function coursePackEntriesFromFiles(files: File[]): CoursePackEntry[] {
  return files.map((file) => ({ path: relativePathOf(file), blob: file }))
}

function suffixOf(path: string): string {
  const name = path.split('/').pop() ?? ''
  const dot = name.lastIndexOf('.')
  if (dot <= 0) {
    return ''
  }
  return name.slice(dot).toLowerCase()
}

function isJunkPath(path: string): boolean {
  const parts = path.split('/').filter(Boolean)
  if (parts.some((part) => part === '__MACOSX' || part.startsWith('.'))) {
    return true
  }
  const name = (parts[parts.length - 1] ?? '').toLowerCase()
  return JUNK_FILE_NAMES.has(name)
}

export function coursePathDisposition(path: string): 'keep' | 'skip' | 'reject' {
  if (!path || path.endsWith('/')) {
    return 'skip'
  }
  const parts = path.split('/')
  if (parts.some((part) => part === '' || part === '.' || part === '..')) {
    return 'reject'
  }
  if (isJunkPath(path)) {
    return 'skip'
  }
  const suffix = suffixOf(path)
  if (BLOCKED_COURSE_SUFFIXES.has(suffix)) {
    return 'reject'
  }
  if (ALLOWED_COURSE_SUFFIXES.has(suffix)) {
    return 'keep'
  }
  return 'skip'
}

export function keepCourseFolderPath(path: string): boolean {
  return coursePathDisposition(path) === 'keep'
}

function folderTitle(paths: string[]): string {
  const first = paths[0] ?? ''
  const root = first.split('/')[0] ?? ''
  if (root && paths.every((path) => path === root || path.startsWith(`${root}/`))) {
    return root
  }
  return 'course'
}

function hasCourseIndex(paths: string[]): boolean {
  const names = new Set(paths)
  if (names.has('index.html') || names.has('index.htm')) {
    return true
  }
  const roots = new Set(paths.map((path) => path.split('/')[0] ?? ''))
  if (roots.size !== 1) {
    return false
  }
  const root = [...roots][0]
  if (!root) {
    return false
  }
  return names.has(`${root}/index.html`) || names.has(`${root}/index.htm`)
}

function zipFileName(title: string): string {
  const cleaned = title.replace(/[^\w\-.\u4e00-\u9fff]+/g, '-').replace(/^-+|-+$/g, '')
  return `${cleaned || 'course'}.zip`
}

export async function packCourseFolderEntries(
  source: CoursePackEntry[]
): Promise<PackedCourseFolder> {
  const kept: CoursePackEntry[] = []
  for (const entry of source) {
    const path = normalizeCoursePath(entry.path)
    const disposition = coursePathDisposition(path)
    if (disposition === 'reject') {
      throw new CourseFolderPackError('Course folder contains a blocked file type')
    }
    if (disposition === 'keep') {
      kept.push({ path, blob: entry.blob })
    }
  }
  if (kept.length === 0) {
    throw new CourseFolderPackError('Course folder is empty')
  }
  if (kept.length > COURSE_FOLDER_MAX_FILES) {
    throw new CourseFolderPackError('Course folder has too many files')
  }
  const paths = kept.map((entry) => entry.path)
  if (!hasCourseIndex(paths)) {
    throw new CourseFolderPackError('Course folder must contain index.html')
  }
  const packed: Record<string, Uint8Array> = {}
  let total = 0
  for (const entry of kept) {
    if (packed[entry.path]) {
      throw new CourseFolderPackError('Course folder has duplicate paths')
    }
    const data = new Uint8Array(await entry.blob.arrayBuffer())
    total += data.byteLength
    if (total > COURSE_FOLDER_MAX_UNPACKED_BYTES) {
      throw new CourseFolderPackError('Course folder is too large')
    }
    packed[entry.path] = data
  }
  const zipped = zipSync(packed)
  if (zipped.byteLength > COURSE_FOLDER_MAX_ZIP_BYTES) {
    throw new CourseFolderPackError('Course folder is too large')
  }
  const title = folderTitle(paths)
  const copy = new Uint8Array(zipped.byteLength)
  copy.set(zipped)
  return {
    file: new File([copy], zipFileName(title), { type: 'application/zip' }),
    title,
  }
}

export async function packCourseFolderFiles(files: File[]): Promise<PackedCourseFolder> {
  return packCourseFolderEntries(coursePackEntriesFromFiles(files))
}

function looksLikeCoursePackage(entries: CoursePackEntry[]): boolean {
  if (entries.length > 1) {
    return true
  }
  return entries.some((entry) => normalizeCoursePath(entry.path).includes('/'))
}

export async function prepareCourseUpload(
  source: CoursePackEntry[]
): Promise<PreparedCourseUpload> {
  if (source.length === 0) {
    throw new CourseFolderPackError('Course upload is empty')
  }
  if (looksLikeCoursePackage(source)) {
    return packCourseFolderEntries(source)
  }
  const entry = source[0]
  if (!entry) {
    throw new CourseFolderPackError('Course upload is empty')
  }
  const name = (entry.blob instanceof File ? entry.blob.name : entry.path).toLowerCase()
  if (name.endsWith('.zip') || name.endsWith('.html') || name.endsWith('.htm')) {
    const file =
      entry.blob instanceof File
        ? entry.blob
        : new File([entry.blob], entry.path.split('/').pop() || 'course.html')
    return { file }
  }
  throw new CourseFolderPackError('Course upload must be HTML, ZIP, or a folder')
}
