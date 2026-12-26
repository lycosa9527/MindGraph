import { unzipSync } from 'fflate'
import { describe, expect, it } from 'vitest'

import {
  CourseFolderPackError,
  coursePackEntriesFromFiles,
  keepCourseFolderPath,
  packCourseFolderFiles,
  prepareCourseUpload,
} from '@/utils/courseResourceFolderPack'

function folderFile(path: string, body: string | Uint8Array): File {
  const name = path.split('/').pop() ?? path
  const file = new File([body], name)
  Object.defineProperty(file, 'webkitRelativePath', { value: path })
  return file
}

describe('keepCourseFolderPath', () => {
  it('keeps site files and drops notes plus junk', () => {
    expect(keepCourseFolderPath('郑州省实验/index.html')).toBe(true)
    expect(keepCourseFolderPath('郑州省实验/assets/app.js')).toBe(true)
    expect(keepCourseFolderPath('郑州省实验/项目记录.md')).toBe(false)
    expect(keepCourseFolderPath('郑州省实验/.DS_Store')).toBe(false)
    expect(keepCourseFolderPath('__MACOSX/index.html')).toBe(false)
    expect(keepCourseFolderPath('lesson/../index.html')).toBe(false)
  })
})

describe('packCourseFolderFiles', () => {
  it('zips a selected folder and skips a notes file', async () => {
    const packed = await packCourseFolderFiles([
      folderFile('郑州省实验/index.html', '<!DOCTYPE html><html><body>ok</body></html>'),
      folderFile('郑州省实验/assets/app.js', 'console.log(1)'),
      folderFile('郑州省实验/images/cover.png', new Uint8Array([1, 2, 3])),
      folderFile('郑州省实验/项目记录.md', '# notes'),
    ])
    expect(packed.title).toBe('郑州省实验')
    expect(packed.file.name).toBe('郑州省实验.zip')
    const unpacked = unzipSync(new Uint8Array(await packed.file.arrayBuffer()))
    expect(Object.keys(unpacked).sort()).toEqual([
      '郑州省实验/assets/app.js',
      '郑州省实验/images/cover.png',
      '郑州省实验/index.html',
    ])
  })

  it('rejects a folder without index.html', async () => {
    await expect(
      packCourseFolderFiles([folderFile('lesson/app.js', 'console.log(1)')])
    ).rejects.toBeInstanceOf(CourseFolderPackError)
  })

  it('rejects a parent-segment path', async () => {
    await expect(
      packCourseFolderFiles([
        folderFile('lesson/index.html', '<!DOCTYPE html><html><body>ok</body></html>'),
        folderFile('lesson/../secret.js', 'console.log(1)'),
      ])
    ).rejects.toBeInstanceOf(CourseFolderPackError)
  })
})

describe('prepareCourseUpload', () => {
  it('keeps a single HTML file as-is', async () => {
    const file = new File(['<!DOCTYPE html><html><body>ok</body></html>'], 'lesson.html', {
      type: 'text/html',
    })
    const prepared = await prepareCourseUpload(coursePackEntriesFromFiles([file]))
    expect(prepared.file).toBe(file)
  })

  it('packs a folder selection into a zip', async () => {
    const prepared = await prepareCourseUpload(
      coursePackEntriesFromFiles([
        folderFile('郑州省实验/index.html', '<!DOCTYPE html><html><body>ok</body></html>'),
        folderFile('郑州省实验/项目记录.md', '# notes'),
      ])
    )
    expect(prepared.title).toBe('郑州省实验')
    expect(prepared.file.name).toBe('郑州省实验.zip')
  })
})
