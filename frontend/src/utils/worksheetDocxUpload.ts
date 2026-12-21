/**
 * Upload a captured worksheet diagram and receive the editable DOCX.
 */
import type { CanvasExportLayout } from '@/config/canvasExportOptions'
import type { CanvasWorksheetTextOptions } from '@/config/canvasWorksheetText'
import { resolveWorksheetTopicText } from '@/config/canvasWorksheetText'
import { apiUpload } from '@/utils/apiClient'

export interface WorksheetDocxLabels {
  name: string
  className: string
  date: string
  instructionPrefix: string
  defaultInstruction: string
}

export async function uploadWorksheetDocx(input: {
  diagramBlob: Blob
  diagramBBlob?: Blob
  title: string
  layout: CanvasExportLayout
  worksheetText: CanvasWorksheetTextOptions
  compare: boolean
  labelA: string
  labelB: string
  labels: WorksheetDocxLabels
}): Promise<Blob> {
  const { worksheetText, title } = input
  const formData = new FormData()
  formData.append('diagram', input.diagramBlob, 'diagram.png')
  if (input.compare && input.diagramBBlob) {
    formData.append('diagram_b', input.diagramBBlob, 'diagram_b.png')
  }
  formData.append(
    'meta',
    JSON.stringify({
      title,
      layout: input.layout,
      showTopic: worksheetText.showTopic,
      showName: worksheetText.showName,
      showClass: worksheetText.showClass,
      showDate: worksheetText.showDate,
      showInstruction: worksheetText.showInstruction,
      topicText: resolveWorksheetTopicText(worksheetText, title),
      instructionText: worksheetText.instructionText,
      diagramOffsetX: worksheetText.diagramOffsetX,
      diagramOffsetY: worksheetText.diagramOffsetY,
      diagramScale: worksheetText.diagramScale,
      diagramCropTop: worksheetText.diagramCropTop,
      diagramCropRight: worksheetText.diagramCropRight,
      diagramCropBottom: worksheetText.diagramCropBottom,
      diagramCropLeft: worksheetText.diagramCropLeft,
      compareLayout: worksheetText.compareLayout ?? 'horizontal',
      compareRightOffsetX: worksheetText.compareRightOffsetX ?? 0,
      compareRightOffsetY: worksheetText.compareRightOffsetY ?? 0,
      compareRightScale: worksheetText.compareRightScale ?? 1,
      compareRightCropTop: worksheetText.compareRightCropTop ?? 0,
      compareRightCropRight: worksheetText.compareRightCropRight ?? 0,
      compareRightCropBottom: worksheetText.compareRightCropBottom ?? 0,
      compareRightCropLeft: worksheetText.compareRightCropLeft ?? 0,
      labelA: input.compare ? input.labelA : '',
      labelB: input.compare ? input.labelB : '',
      labels: input.labels,
    })
  )
  const response = await apiUpload('/api/export_worksheet_docx', formData)
  if (!response.ok) {
    throw new Error(`DOCX export failed (${response.status})`)
  }
  return response.blob()
}
