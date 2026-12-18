declare module 'vod-js-sdk-v6' {
  interface VodJsUploader {
    on: (event: string, handler: (info: { percent?: number }) => void) => void
    done: () => Promise<{ fileId?: string }>
  }

  class TcVod {
    constructor(options: {
      getSignature: () => Promise<string>
      allowReport?: boolean
      enableRaceRegion?: boolean
    })
    upload: (options: { mediaFile: File }) => VodJsUploader
  }

  export default TcVod
}

declare module 'tcplayer.js/dist/tcplayer.min.css'

declare module 'tcplayer.js' {
  interface TcPlayerInstance {
    dispose: () => void
    on: (event: string, handler: () => void) => void
    currentTime: (seconds?: number) => number
    duration: () => number
    buffered?: () => TimeRanges
    pause: () => void
    play: () => Promise<void> | void
  }

  function TCPlayer(
    containerId: string,
    options: {
      fileID: string
      appID: string
      psign: string
      licenseUrl: string
      licenseKey?: string
      language?: string
      autoplay?: boolean
      preload?: 'auto' | 'meta' | 'none'
      hlsConfig?: {
        maxBufferLength: number
        maxMaxBufferLength: number
        backBufferLength: number
        startFragPrefetch: boolean
      }
      controls?: boolean
      muted?: boolean
      width?: string | number
      height?: string | number
    }
  ): TcPlayerInstance

  export default TCPlayer
}
