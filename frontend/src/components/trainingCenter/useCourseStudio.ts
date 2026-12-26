import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'

import { safeRandomUUID } from '@/utils/safeRandomUUID'
import type { CenterCourse } from '@/utils/trainingCenterApi'
import {
  PART_SIZE,
  type StudioJob,
  createStudioJob,
  listStudioJobs,
  studioError,
  uploadStudioPart,
} from '@/utils/trainingCenterStudio'

interface Transfer {
  key: string
  courseId: string
  file: File
  title: string
  order: number
  job?: StudioJob
  state: 'waiting' | 'uploading' | 'paused'
  error: string
  cancel: boolean
}

// Owned by the management page, not the selected course or its keyed forms.
export function useCourseStudio(enabled: () => boolean) {
  const transfers = ref<Transfer[]>([])
  const jobs = ref<StudioJob[]>([])
  const error = ref('')
  const loaded = ref(false)
  const pending = computed(() => transfers.value.filter((item) => item.state !== 'paused'))
  const active = computed(() => pending.value.length)
  let timer: number | undefined
  let stopped = false
  let generation = 0
  let lastCourse = ''

  function update(job: StudioJob): void {
    const i = jobs.value.findIndex((item) => item.id === job.id)
    if (i < 0) jobs.value.push(job)
    else if (jobs.value[i].version <= job.version) jobs.value[i] = job
  }

  function forget(id: string): void {
    generation++
    jobs.value = jobs.value.filter((job) => job.id !== id)
    transfers.value = transfers.value.filter((item) => item.job?.id !== id)
  }

  async function refresh(): Promise<void> {
    const ticket = ++generation
    window.clearTimeout(timer)
    try {
      const { items } = await listStudioJobs()
      if (ticket !== generation) return
      jobs.value = items
      // A teammate may have discarded the incomplete job or finished processing it.
      transfers.value = transfers.value.filter((item) => {
        if (item.state !== 'paused' || !item.job) return true
        const latest = items.find((job) => job.id === item.job?.id)
        if (latest?.state !== 'uploading') return false
        item.job = latest
        return true
      })
      error.value = ''
      loaded.value = true
    } catch (reason) {
      if (ticket === generation) error.value = studioError(reason)
    } finally {
      if (!stopped && ticket === generation && enabled()) {
        timer = window.setTimeout(refresh, 5000)
      }
    }
  }

  watch(
    enabled,
    (on) => {
      if (on) void refresh()
      else {
        generation++
        window.clearTimeout(timer)
      }
    },
    { immediate: true }
  )

  onBeforeUnmount(() => {
    stopped = true
    generation++
    window.clearTimeout(timer)
  })

  function remove(item: Transfer): void {
    transfers.value = transfers.value.filter((row) => row.key !== item.key)
  }

  async function transfer(item: Transfer): Promise<void> {
    item.state = 'uploading'
    try {
      if (!item.job) {
        item.job = await createStudioJob(
          item.courseId,
          item.title,
          item.order,
          item.file.size,
          item.key
        )
      } else {
        // A lost PUT response does not imply that the server missed the bytes.
        const { items } = await listStudioJobs()
        const latest = items.find((job) => job.id === item.job?.id)
        if (!latest) {
          remove(item)
          return
        }
        item.job = latest
      }
      while (item.job.state === 'uploading' && !stopped) {
        const start = item.job.uploaded
        if (start % PART_SIZE || start >= item.file.size || item.cancel)
          throw new Error('upload_failed')
        const next = await uploadStudioPart(item.job, item.file)
        if (next.uploaded <= start && next.state === 'uploading') throw new Error('upload_failed')
        item.job = next
      }
      update(item.job)
      remove(item)
    } catch (reason) {
      item.state = 'paused'
      item.error = item.cancel ? '' : studioError(reason, 'trainingCenter.studio.upload_failed')
      item.cancel = false
    } finally {
      if (!stopped) {
        void refresh()
        pump()
      }
    }
  }

  function pump(): void {
    while (pending.value.filter((item) => item.state === 'uploading').length < 2) {
      const waiting = pending.value.filter((item) => item.state === 'waiting')
      const next = waiting.find((item) => item.courseId !== lastCourse) ?? waiting[0]
      if (!next) break
      lastCourse = next.courseId
      void transfer(next)
    }
  }

  function enqueue(course: CenterCourse, files: File[]): number {
    let order = Math.max(
      0,
      ...course.lessons.map((l) => l.sort_order),
      ...jobs.value.filter((job) => job.course_id === course.id).map((job) => job.sort_order),
      ...transfers.value.filter((item) => item.courseId === course.id).map((item) => item.order)
    )
    let invalid = 0
    for (const file of files) {
      if (!/\.mp4$/i.test(file.name) || file.size < 12 || file.size > 4 * 1024 ** 3) {
        invalid++
        continue
      }
      transfers.value.push({
        key: safeRandomUUID(),
        courseId: course.id,
        file,
        title:
          file.name
            .slice(0, -4)
            .replace(/[\r\n]/g, ' ')
            .trim()
            .slice(0, 200) || 'MP4',
        order: Math.min(++order, 1000),
        state: 'waiting',
        error: '',
        cancel: false,
      })
    }
    pump()
    return invalid
  }

  function resume(item: Transfer): void {
    if (item.state !== 'paused') return
    item.error = ''
    item.state = 'waiting'
    pump()
  }

  function pause(item: Transfer): void {
    if (item.state === 'uploading') item.cancel = true
    else if (item.job) item.state = 'paused'
    else remove(item)
  }

  return reactive({
    jobs,
    transfers,
    active,
    error,
    loaded,
    refresh,
    enqueue,
    resume,
    pause,
    update,
    forget,
  })
}

export type CourseStudioState = ReturnType<typeof useCourseStudio>
