export const observationLabels = {
  facing: '面向摄像头',
  turned: '头部偏离',
  unknown: '无法判断',
} as const

export type VideoObservation = keyof typeof observationLabels
export type VideoObservationCounts = Record<VideoObservation, number>

type FaceMatrix = { data: ArrayLike<number> }
type FaceLandmarker = {
  detectForVideo(video: HTMLVideoElement, timestamp: number): {
    facialTransformationMatrixes: FaceMatrix[]
  }
  close(): void
}

type VisionSdk = {
  FilesetResolver: { forVisionTasks(path: string): Promise<unknown> }
  FaceLandmarker: {
    createFromOptions(files: unknown, options: {
      baseOptions: { modelAssetPath: string }
      runningMode: 'VIDEO'
      numFaces: number
      outputFacialTransformationMatrixes: boolean
    }): Promise<FaceLandmarker>
  }
}

export async function createVideoFaceLandmarker() {
  const root = (
    import.meta.env.VITE_VIDEO_OBSERVATION_SDK_URL
    || 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21'
  ).replace(/\/$/, '')
  const model = import.meta.env.VITE_VIDEO_OBSERVATION_MODEL_URL
    || 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task'
  const vision = await import(/* @vite-ignore */ `${root}/vision_bundle.mjs`) as VisionSdk
  const files = await vision.FilesetResolver.forVisionTasks(`${root}/wasm`)
  return vision.FaceLandmarker.createFromOptions(files, {
    baseOptions: { modelAssetPath: model },
    runningMode: 'VIDEO',
    numFaces: 2,
    outputFacialTransformationMatrixes: true,
  })
}

export function classifyVideoObservation(matrices: FaceMatrix[]): VideoObservation {
  const data = matrices.length === 1 ? matrices[0]?.data : undefined
  if (!data || data.length !== 16) return 'unknown'

  // This is the angle of the face normal relative to the camera axis.
  const x = data[2]!
  const y = data[6]!
  const z = data[10]!
  if (![x, y, z].every(Number.isFinite) || z <= 0 || Math.hypot(x, y, z) < 0.01) return 'unknown'
  const degrees = Math.atan2(Math.hypot(x, y), z) * 180 / Math.PI
  if (degrees <= 18) return 'facing'
  if (degrees >= 28) return 'turned'
  return 'unknown'
}
