export type TrainingState = 'none' | 'live' | 'paused' | 'ended'

export interface TrainingTopicOption {
  id: string
  label: string
  item_a?: string | null
  item_b?: string | null
  prompt?: string | null
  /** Finished diagram from preload. Selecting the set shows this at once. */
  spec?: Record<string, unknown> | null
  /** Keywords this spec was generated for. A later edit drops the picture. */
  spec_key?: string | null
  /** Entrance for this set. Empty means the row is already on the card. */
  anim?: TrainingOverlayAnim | null
}

export type TrainingSpotlightShape = 'circle' | 'rect'
export type TrainingArrowColor = 'red' | 'amber' | 'green' | 'blue' | 'violet' | 'stone'
export type TrainingArrowLine = 'solid' | 'dashed' | 'thick'
export type TrainingTextAlign = 'left' | 'center' | 'right'
export type TrainingRoleDepth = 'behind' | 'front'
/** LibreOffice basic shapes, plus a plain text box. */
export type TrainingInsertForm =
  | 'rect'
  | 'round'
  | 'ellipse'
  | 'diamond'
  | 'triangle'
  | 'arrow'
  | 'star'
  | 'callout'
  | 'hexagon'
  | 'line'
  | 'box'
export type TrainingShapeDash = 'solid' | 'dash' | 'dot'

/** Share of a picture trimmed from each side, 0 to 1. */
export interface TrainingImageCrop {
  l: number
  t: number
  r: number
  b: number
}
export type TrainingInsertField = 'date' | 'time' | 'slide'
export type TrainingTransitionEffect =
  | 'none'
  | 'smooth'
  | 'fade'
  | 'cut'
  | 'wipe'
  | 'shape'
  | 'dissolve'
  | 'news'
  | 'wheel'
  | 'blinds'
  | 'comb'
  | 'uncover'
  | 'split'
export type TrainingTransitionDirection = 'left' | 'right' | 'up' | 'down'

export interface TrainingSlideTransition {
  effect: Exclude<TrainingTransitionEffect, 'none'>
  direction: TrainingTransitionDirection
  duration: number
}

export type TrainingAnimEffect =
  | 'none'
  | 'appear'
  | 'fade'
  | 'fly'
  | 'wipe'
  | 'blinds'
  | 'zoom'
  | 'float'
  | 'box'
  | 'pulse'
  | 'spin'
  | 'teeter'
  | 'fadeOut'
  | 'flyOut'
  | 'zoomOut'
  | 'ring'
/** When an animation starts: on a click, with the one before it, or after it (default). */
export type TrainingAnimStart = 'click' | 'with' | 'after'

export interface TrainingOverlayAnim {
  effect: Exclude<TrainingAnimEffect, 'none'>
  duration: number
  order: number
  /** Synced to the voiceover: starts this many ms after the reading begins. */
  at?: number
  /** Subtitle phrase (0-based) the start time was taken from. */
  cue?: number
  start?: TrainingAnimStart
}

/** Entrance for one diagram node or a canvas control. Shares the play order with slide objects. */
export interface TrainingNodeAnim extends TrainingOverlayAnim {
  node: string
  /** Visible name of a canvas control, kept so the animation column can show it. */
  label?: string
}

export interface TrainingStepOverlay {
  /** Stable id so an animation stays on this object. */
  id?: string
  kind: 'arrow' | 'emoji' | 'text' | 'spotlight' | 'topics' | 'role' | 'shape' | 'table' | 'image'
  /** Entrance for this object. Empty means it is already on the slide. */
  anim?: TrainingOverlayAnim | null
  x?: number
  y?: number
  x2?: number
  y2?: number
  w?: number
  h?: number
  r?: number
  size?: number
  shape?: TrainingSpotlightShape
  /** Basic shape, or `box` for a plain text box. */
  form?: TrainingInsertForm
  /** Live field. The shown text is filled when the slide is drawn. */
  field?: TrainingInsertField
  color?: TrainingArrowColor
  line?: TrainingArrowLine
  align?: TrainingTextAlign
  bold?: boolean
  italic?: boolean
  ink?: string
  stroke?: string
  /** Text-box fill. `none` is clear; a hex colour replaces the cream bubble. */
  fill?: string
  /** Drop shadow. `false` removes the bubble's own shadow. */
  shadow?: boolean
  glyph?: string
  role?: string
  /** Uploaded mascot WebP. Playback fills src from this id. */
  asset_id?: string | null
  src?: string | null
  depth?: TrainingRoleDepth
  text?: string
  /** Uploaded picture placed like a mascot, kept distinct from a WebP mascot. */
  link?: 'image'
  /** Text box placed by a slide layout (版式). */
  slot?: TrainingSlideSlot
  /** Typeface for a text box, shape or table. Absent means the app font. */
  font?: TrainingTextFont
  /** Bullet or numbered lines in a text box. */
  list?: TrainingTextList
  /** Line spacing multiplier for a text box. */
  leading?: number
  /** Objects sharing a group id select and move together. */
  group?: string
  /** Outline width of a shape, in pixels. */
  weight?: number
  dash?: TrainingShapeDash
  /** Table: first row styled as a header. */
  header?: boolean
  /** Picture: trimmed edges. */
  crop?: TrainingImageCrop | null
  /** Clockwise turn in degrees for a text box, shape, table or picture. */
  rot?: number
  /** Table: background per cell, same shape as the cell text; '' leaves it clear. */
  shade?: string[][]
}

export type TrainingTextFont = 'sans' | 'serif' | 'kai' | 'mono' | 'round'
export type TrainingTextList = 'bullet' | 'number'

/** Page behind the slide: a colour and/or an uploaded picture. */
export interface TrainingSlideBackground {
  color?: string
  asset_id?: string
  image_url?: string
}

/** A box on the slide page in percent: center x/y, width, height. */
export interface TrainingBox {
  x: number
  y: number
  w: number
  h: number
}

export type TrainingSubtitlePosition = 'bottom' | 'top'
export type TrainingSubtitleSize = 'sm' | 'md' | 'lg'
export type TrainingSubtitleLook = 'band' | 'outline' | 'card'

/** How the voiceover line shows on screen while the glasses speak it. */
export interface TrainingSubtitle {
  show: boolean
  position: TrainingSubtitlePosition
  size: TrainingSubtitleSize
  look: TrainingSubtitleLook
  /** Ink. Absent means the look's own default. */
  color?: string
}

export type TrainingSlideLayout =
  'diagram' | 'title-slide' | 'title' | 'title-sub' | 'side' | 'caption'
export type TrainingSlideSlot = 'title' | 'subtitle' | 'body' | 'caption'

export interface TrainingCourseStep {
  id?: string
  position: number
  type: 'canvas' | 'slide' | 'video' | 'page'
  diagram_type?: string | null
  /** Subtitle style for the line the glasses speak. Absent means the default look. */
  subtitle?: TrainingSubtitle | null
  /** Where the diagram sits on the page. Absent means it fills the page. */
  diagram_box?: TrainingBox | null
  /** The slide is the live canvas, with its top and bottom toolbars, not a diagram box. */
  full_canvas?: boolean
  /** Slide layout (版式). Absent means the diagram fills the page. */
  layout?: TrainingSlideLayout | null
  /** Kept in the builder, skipped when the course plays. */
  hidden?: boolean
  /** Page colour or picture. Absent means a white page. */
  background?: TrainingSlideBackground | null
  topic_options?: TrainingTopicOption[]
  asset_id?: string | null
  asset_url?: string | null
  voice_asset_id?: string | null
  voice_url?: string | null
  /** Script for the slide voiceover. Separate from the line the glasses speak. */
  voice_line?: string | null
  /** Speech rate used the last time the slide voiceover was generated. */
  voice_rate?: number | null
  /** DashScope voice that read the slide voiceover. */
  voice_name?: string | null
  /** Subtitle style for the slide voiceover. Absent means the default look. */
  voice_subtitle?: TrainingSubtitle | null
  /** Recording the glasses speak. Separate from the slide voiceover. */
  glasses_voice_asset_id?: string | null
  glasses_voice_url?: string | null
  music_asset_id?: string | null
  music_url?: string | null
  thumb_id?: string | null
  thumb_url?: string | null
  overlays?: TrainingStepOverlay[]
  page_key?: string | null
  pull_users?: boolean
  mandatory?: boolean
  always_play?: boolean
  vod_media_id?: string | null
  vod_autoplay?: boolean
  vod_width?: number | null
  vod_height?: number | null
  mindmap_canvas_mode?: 'legacy' | 'v2' | null
  modal_key?: string | null
  focus_key?: string | null
  notes?: string | null
  /** Line MindGlass shows and speaks when it scans this slide's code. */
  glasses_line?: string | null
  /** How the whole diagram enters. The choices depend on the diagram type. */
  glasses_reveal?: string | null
  /** Draw the play code on this slide. */
  glasses_qr?: boolean
  /** Milliseconds between bubbles when the animation plays. */
  glasses_pace?: number | null
  /** How this slide enters. Empty means it appears at once. */
  transition?: TrainingSlideTransition | null
  /** `click` waits for a click between animations. Absent plays them through. */
  anim_advance?: 'auto' | 'click' | '' | null
  /** Entrances for individual diagram nodes on a canvas slide. */
  node_anims?: TrainingNodeAnim[] | null
  /** Speech rate used the last time the glasses voiceover was generated. */
  glasses_rate?: number | null
  /** DashScope voice that read the glasses line. */
  glasses_voice_name?: string | null
  /** Drag-to-build practice. Absent means off. */
  interact?: TrainingInteract | null
  /** Diagram type students fill in during class. Absent means the exercise is off. */
  interact_diagram?: string | null
  /** Two diagrams the class votes between. Absent means the slide has no vote. */
  vote?: TrainingVote | null
  /** Saved canvas spec for this slide. Reloads the same nodes and edges. */
  diagram_spec?: Record<string, unknown> | null
}

/** One side of a left-versus-right vote. */
export interface TrainingVoteSide {
  diagram_type: string
  diagram_spec?: Record<string, unknown> | null
}

/** Left and right diagrams shown together, with a vote box under them. */
export interface TrainingVote {
  left: TrainingVoteSide
  right: TrainingVoteSide
}

export type TrainingInteractMode = 'drag'

export interface TrainingInteractBlank {
  node_id: string
  answer: string
  /** Shown when a drag-to-build drop on this node is wrong. */
  hint?: string
}

export interface TrainingInteract {
  mode: TrainingInteractMode
  blanks: TrainingInteractBlank[]
  /** Teacher picked the blanks. Playback holds the slide until the diagram is built. */
  sequence_saved: boolean
}

export interface TrainingCourse {
  id: string
  title: string
  title_i18n?: { zh?: string; en?: string }
  description: string
  description_i18n?: { zh?: string; en?: string }
  status: 'draft' | 'ready'
  is_system: boolean
  cover_url?: string | null
  menu_label?: string
  first_step?: TrainingCourseStep | null
  steps?: TrainingCourseStep[]
  updated_at?: string | null
  /** When the author last published. Classes play that copy; null is never published. */
  published_at?: string | null
  /** The draft differs from what classes play. Only on the builder (draft) payload. */
  unpublished_changes?: boolean
  /** Counts draft saves. A save sends it back so an older tab cannot overwrite newer work. */
  draft_version?: number
}

export interface TrainingSnapshot {
  state: TrainingState
  session_id: string | null
  org_id: number | null
  seq: number
  diagram_type: string | null
  topic_options: TrainingTopicOption[]
  instructor_id: number | null
  instructor_name: string | null
  started_at?: number
  expires_at?: number
  course_id?: string | null
  step_index?: number
  step_count?: number
  step?: TrainingCourseStep | null
  pull_users?: boolean
}

export interface TrainingOrgRow {
  id: number
  name: string
  code: string
}

export interface TrainingReady {
  org_id: number
  teacher_total: number
  online_now: number
}

export interface TrainingRosterRow {
  user_id: number
  name?: string
  page_key?: string | null
  diagram_type?: string | null
  option_id?: string | null
  option_label?: string | null
  generate_state?: string
  updated_at?: number
}

export interface TrainingRosterSummary {
  online: number
  generating: number
  done: number
}
