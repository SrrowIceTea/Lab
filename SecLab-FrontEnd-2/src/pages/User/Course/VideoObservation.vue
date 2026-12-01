<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  createVideoObservationUploader, getVideoObservationErrorMessage, listVideoObservationClasses, type VideoObservationClass,
} from '../../../api'
import {
  classifyVideoObservation, createVideoFaceLandmarker, observationLabels, type VideoObservationCounts,
} from '../../../utils/videoObservation'

const props = defineProps<{ courseId: number; player: HTMLVideoElement | null }>()
const classes = ref<VideoObservationClass[]>([])
const classId = ref<number | null>(null)
const loadingClasses = ref(false)
const starting = ref(false)
const enabled = ref(false)
const preview = ref<HTMLVideoElement | null>(null)
const status = ref('')
const classError = ref('')
const error = ref('')
const uploadError = ref(false)
const canUseCamera = typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia

type Session = {
  stream: MediaStream
  detector: Awaited<ReturnType<typeof createVideoFaceLandmarker>>
  upload: ReturnType<typeof createVideoObservationUploader> | null
  counts: VideoObservationCounts
  sent: number
  sending: boolean
  lastPosition: number
}

let generation = 0
let session: Session | undefined
let timer: number | undefined

function sampleCount(current: Session) {
  const { facing, turned, unknown } = current.counts
  return facing + turned + unknown
}

async function loadClasses() {
  loadingClasses.value = true
  classError.value = ''
  try {
    classes.value = await listVideoObservationClasses(props.courseId)
    if (!enabled.value && !starting.value) {
      classId.value = classes.value.length === 1 ? classes.value[0]!.teachingClassId : null
    }
  } catch (reason) {
    classError.value = getVideoObservationErrorMessage(reason, '教学班加载失败，请重试。')
  } finally {
    loadingClasses.value = false
  }
}

async function sync(current: Session, final = false) {
  if (!current.upload) return
  const total = sampleCount(current)
  if (total <= current.sent || (current.sending && !final)) return
  const attempt = generation
  if (!final) current.sending = true
  try {
    await current.upload({ ...current.counts })
    current.sent = Math.max(current.sent, total)
    if (generation === attempt && current.sent === sampleCount(current)) uploadError.value = false
  } catch {
    if (generation === attempt && current.sent < total) uploadError.value = true
  } finally {
    if (!final) current.sending = false
  }
}

function stop() {
  generation++
  window.clearInterval(timer)
  const current = session
  session = undefined
  enabled.value = false
  starting.value = false
  if (!current) return
  current.stream.getTracks().forEach((track) => track.stop())
  if (preview.value) preview.value.srcObject = null
  current.detector.close()
  void sync(current, true)
}

function sample() {
  const current = session
  const player = props.player
  const camera = preview.value
  if (!current || !player || !camera || player.paused || player.ended || player.seeking || document.hidden
    || player.readyState < HTMLMediaElement.HAVE_FUTURE_DATA
    || camera.readyState < HTMLMediaElement.HAVE_CURRENT_DATA
    || player.currentTime === current.lastPosition) return

  current.lastPosition = player.currentTime
  try {
    const result = current.detector.detectForVideo(camera, performance.now())
    const state = classifyVideoObservation(result.facialTransformationMatrixes)
    current.counts[state]++
    status.value = observationLabels[state]
    if (current.upload && sampleCount(current) - current.sent >= 10) void sync(current)
  } catch {
    stop()
    error.value = '人脸检测中断，请重新开启摄像头。'
  }
}

async function start() {
  if (!canUseCamera || starting.value || enabled.value) return
  const targetClass = classId.value
  const attempt = ++generation
  starting.value = true
  error.value = ''
  uploadError.value = false
  let model: Session['detector'] | undefined
  let media: MediaStream | undefined
  try {
    const upload = targetClass === null ? null
      : createVideoObservationUploader(props.courseId, targetClass, crypto.randomUUID())
    model = await createVideoFaceLandmarker()
    if (attempt !== generation) return
    media = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: 'user', width: { ideal: 320 }, height: { ideal: 240 }, frameRate: { ideal: 12 } },
    })
    if (attempt !== generation) return
    media.getVideoTracks().forEach((track) => track.addEventListener('ended', () => {
      if (attempt !== generation) return
      stop()
      error.value = '摄像头已断开。'
    }, { once: true }))
    session = {
      stream: media, detector: model, upload, counts: { facing: 0, turned: 0, unknown: 0 },
      sent: 0, sending: false, lastPosition: -1,
    }
    model = undefined
    media = undefined
    status.value = '课程视频播放时开始采样'
    enabled.value = true
    timer = window.setInterval(sample, 1000)
  } catch (reason) {
    if (attempt !== generation) return
    error.value = reason instanceof DOMException && reason.name === 'NotAllowedError'
      ? '未获得摄像头权限。'
      : model ? '无法打开摄像头，请确认设备可用。' : '人脸检测模型加载失败，请检查网络后重试。'
  } finally {
    media?.getTracks().forEach((track) => track.stop())
    model?.close()
    if (attempt === generation) starting.value = false
  }
}

function suspend() {
  if (!session) return
  status.value = '采样已暂停'
  void sync(session, true)
}

function onVisibilityChange() {
  if (document.hidden) suspend()
}

watch(preview, (element) => {
  if (!element || !session) return
  element.srcObject = session.stream
  void element.play().catch(() => {
    if (preview.value !== element || !session) return
    stop()
    error.value = '摄像头预览无法播放，请重试。'
  })
})

watch(() => props.player, (player, _previous, onCleanup) => {
  const events = ['pause', 'ended', 'waiting', 'seeking'] as const
  events.forEach((event) => player?.addEventListener(event, suspend))
  onCleanup(() => events.forEach((event) => player?.removeEventListener(event, suspend)))
}, { immediate: true })

onMounted(() => {
  if (canUseCamera) void loadClasses()
  document.addEventListener('visibilitychange', onVisibilityChange)
  window.addEventListener('pagehide', stop)
})
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', onVisibilityChange)
  window.removeEventListener('pagehide', stop)
  stop()
})
</script>

<template>
  <section class="min-w-0 rounded-xl border border-base-300 bg-base-100 p-4" aria-labelledby="course-camera-heading">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <h2 id="course-camera-heading" class="flex items-center gap-2 text-base font-semibold">
        <i class="fas fa-camera text-primary" aria-hidden="true"></i>
        摄像头观察
      </h2>
      <button v-if="enabled || starting" type="button" class="btn btn-sm btn-outline shrink-0" @click="stop">
        {{ starting ? '取消开启' : '关闭摄像头' }}
      </button>
      <button v-else type="button" class="btn btn-sm btn-outline shrink-0" :disabled="!canUseCamera" @click="start">
        开启摄像头
      </button>
    </div>
    <p class="mt-2 text-xs leading-relaxed text-base-content/70">自愿开启。前台播放时在本机分析头部朝向，可选择同步到教学班。</p>
    <label v-if="classes.length" class="mt-3 grid min-w-0 gap-1 text-xs">
      同步到教学班
      <select v-model="classId" class="select select-bordered select-sm w-full min-w-0" :disabled="enabled || starting">
        <option :value="null">仅本机观察</option>
        <option v-for="item in classes" :key="item.teachingClassId" :value="item.teachingClassId">
          {{ item.academicYear }}学年 · 第{{ item.semester }}学期 · {{ item.className }}
        </option>
      </select>
    </label>
    <p v-if="!canUseCamera" class="mt-2 text-sm">摄像头需要 HTTPS 或 localhost，并需要浏览器支持。</p>
    <p v-else-if="loadingClasses" class="mt-2 text-sm" role="status">正在加载教学班…</p>
    <p v-else-if="!classes.length && !classError" class="mt-2 text-sm">
      当前账号尚未加入安排了这门课程的教学班，可以先在本机观察。
    </p>
    <div v-if="classError" class="mt-2 flex flex-wrap items-center gap-2 text-sm">
      <p class="text-warning" role="status">{{ classError }} 可先在本机观察。</p>
      <button type="button" class="btn btn-xs" :disabled="enabled || starting || loadingClasses" @click="loadClasses">重试加载教学班</button>
    </div>
    <p v-if="starting" class="mt-2 text-sm" role="status">正在准备检测模型和摄像头…</p>
    <div v-if="enabled" class="mt-3 min-w-0 space-y-2">
      <video
        ref="preview"
        autoplay
        muted
        playsinline
        class="block aspect-[4/3] w-full rounded-lg bg-black object-contain"
        aria-label="本机摄像头预览"
      ></video>
      <p class="break-words text-sm text-base-content/80" role="status">{{ status }}</p>
    </div>
    <p v-if="error" class="mt-2 text-sm text-error" role="alert">{{ error }}</p>
    <p v-if="uploadError" class="mt-2 text-sm text-warning" role="status">部分统计暂未同步。</p>
  </section>
</template>
