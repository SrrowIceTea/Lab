<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getVideoObservationErrorMessage, getVideoObservationSummary, type VideoObservationSummary } from '../../../../api'
import { observationLabels } from '../../../../utils/videoObservation'

const props = defineProps<{ teachingClassId: number; courseId: number }>()
const summary = ref<VideoObservationSummary | null>(null)
const loading = ref(false)
const error = ref('')
const categories = [
  { key: 'facing', color: '#177d6d' },
  { key: 'turned', color: '#cb751a' },
  { key: 'unknown', color: '#76839a' },
] as const

const total = computed(() => categories.reduce((sum, item) => sum + (summary.value?.[item.key] ?? 0), 0))
const slices = computed(() => categories.map(({ key, color }) => {
  const count = summary.value?.[key] ?? 0
  return { key, label: observationLabels[key], color, count, share: total.value ? count / total.value : 0 }
}))
const pie = computed(() => {
  const visible = slices.value.filter(({ count }) => count > 0)
  if (visible.length === 1) return visible[0]!.color
  let offset = 0
  const stops = visible.map(({ color, share }) => {
    const start = offset
    offset += share * 100
    return `${color} ${start}% ${offset}%`
  })
  return `conic-gradient(${stops.join(', ')})`
})
const formatShare = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 })

let lastRequest = 0

async function refresh() {
  const request = ++lastRequest
  loading.value = true
  error.value = ''
  try {
    const result = await getVideoObservationSummary(props.teachingClassId, props.courseId)
    if (request === lastRequest) summary.value = result
  } catch (reason) {
    if (request === lastRequest) error.value = getVideoObservationErrorMessage(reason, '视频观察统计加载失败。')
  } finally {
    if (request === lastRequest) loading.value = false
  }
}

watch(() => [props.teachingClassId, props.courseId], () => {
  summary.value = null
  void refresh()
}, { immediate: true })
</script>

<template>
  <div class="panel-head">
    <div>
      <h2>课程视频观察分布</h2>
      <p>饼图按采样次数计算，头部朝向仅供课堂观察参考。</p>
    </div>
    <button type="button" class="secondary-button" :disabled="loading" @click="refresh">刷新统计</button>
  </div>
  <div v-if="loading && !summary" class="loading-state" role="status">正在读取视频观察统计…</div>
  <p v-if="error" class="notice error" role="alert">{{ error }}</p>
  <div v-if="summary && total" class="flex flex-wrap items-center justify-center gap-6 p-4">
    <div class="aspect-square w-40 rounded-full" :style="{ background: pie }" aria-hidden="true"></div>
    <div class="min-w-[14rem]">
      <p class="mb-3 text-sm">参与学生 {{ summary.participantCount }} 人 · 共 {{ total }} 次采样</p>
      <ul class="space-y-2 text-sm" aria-label="视频观察采样分布">
        <li v-for="slice in slices" :key="slice.key" class="flex items-center justify-between gap-5">
          <span class="flex items-center gap-2">
            <i class="h-2.5 w-2.5 rounded-full" :style="{ background: slice.color }" aria-hidden="true"></i>
            {{ slice.label }}
          </span>
          <strong>{{ formatShare.format(slice.share) }} · {{ slice.count }} 次</strong>
        </li>
      </ul>
    </div>
  </div>
  <div v-else-if="summary" class="empty-state compact-empty">本班这门课程暂无摄像头观察数据。</div>
</template>
