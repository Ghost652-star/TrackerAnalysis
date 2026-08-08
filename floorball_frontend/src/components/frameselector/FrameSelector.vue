<template>
  <div class="frame-selector">
    <div class="image-container" :style="imageWrapperStyle">
      <video
        v-if="videoUrl"
        ref="videoEl"
        class="image"
        :src="videoUrl"
        @loadedmetadata="onVideoMeta"
        @seeked="onSeeked"
        muted
        playsinline
      ></video>
      <img
        v-else
        :src="thumbUrl"
        class="image"
        @load="onImageLoad"
        ref="image"
      />
      <div class="annotation-box" :style="annotationBoxStyle">
        <div
          v-for="(point, index) in points"
          :key="index"
          class="control-point"
          :style="pointStyle(point)"
          @mousedown="startDrag(index, $event)"
        ></div>
      </div>
      <svg class="foot-line" :viewBox="`0 0 100 100`" preserveAspectRatio="none">
        <polygon :points="polygonPoints" />
      </svg>
    </div>

    <div class="control-panel" v-if="videoUrl">
      <label>时间轴</label>
      <input
        type="range"
        min="0"
        :max="duration || 0"
        step="0.05"
        v-model.number="currentTime"
        @input="onSeekInput"
        style="width: 100%"
      />
      <div class="time-row">
        <span>{{ formatTime(currentTime) }} / {{ formatTime(duration) }}</span>
        <span>约第 {{ currentFrame }} 帧</span>
      </div>
      <div class="btn-row">
        <button type="button" class="primary-btn" @click="saveKeyframe">保存当前关键帧</button>
        <button type="button" class="secondary-btn" @click="loadNearestKeyframePoints">
          加载最近关键帧角点
        </button>
      </div>
      <p class="hint">镜头明显移动时，请再保存一次关键帧。标几次由你决定（至少 1 次）。</p>
      <ul class="kf-list" v-if="keyframes.length">
        <li v-for="kf in keyframes" :key="kf.frame">
          <button type="button" class="link" @click="jumpToKeyframe(kf)">
            {{ formatTime(kf.time) }}（帧 {{ kf.frame }}）
          </button>
          <button type="button" class="link danger" @click="removeKeyframe(kf.frame)">删除</button>
        </li>
      </ul>
      <p v-else class="hint warn">尚未保存关键帧，请调整四角后点击「保存当前关键帧」。</p>
    </div>

    <div class="control-panel">
      <label>边框宽度 (px): </label>
      <input type="number" v-model.number="borderWidth" min="0" @input="updateWrapperStyle" />
    </div>
  </div>
</template>

<script setup>
  import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue';

  const emit = defineEmits(['update:borderWidth', 'update:points', 'update:calibration']);

  const props = defineProps({
    thumbUrl: {
      type: String,
      default: '',
    },
    videoUrl: {
      type: String,
      default: '',
    },
  });

  const videoEl = ref(null);
  const image = ref(null);
  const borderWidth = ref(10);
  const imageWidth = ref(0);
  const imageHeight = ref(0);
  const duration = ref(0);
  const currentTime = ref(0);
  const assumedFps = ref(30);
  const keyframes = ref([]);

  const points = ref([
    { x: 20, y: 20 },
    { x: 80, y: 20 },
    { x: 80, y: 80 },
    { x: 20, y: 80 },
  ]);
  const isDragging = ref(false);
  const dragIndex = ref(-1);
  const offsetX = ref(0);
  const offsetY = ref(0);
  const scale = ref(1);

  const currentFrame = computed(() => Math.round(currentTime.value * assumedFps.value));

  const polygonPoints = computed(() =>
    points.value.map((p) => `${p.x},${p.y}`).join(' ')
  );

  const imageWrapperStyle = computed(() => ({
    position: 'relative',
    padding: `${borderWidth.value * scale.value}px`,
    border: '2px solid #808080',
    display: 'inline-block',
  }));

  const annotationBoxStyle = computed(() => ({
    position: 'absolute',
    top: '0',
    left: '0',
    width: '100%',
    height: '100%',
    clipPath: `polygon(
    ${points.value[0].x}% ${points.value[0].y}%,
    ${points.value[1].x}% ${points.value[1].y}%,
    ${points.value[2].x}% ${points.value[2].y}%,
    ${points.value[3].x}% ${points.value[3].y}%)`,
    border: '2px solid #2196F3',
  }));

  const pointStyle = (point) => ({
    position: 'absolute',
    left: `${point.x}%`,
    top: `${point.y}%`,
    width: '20px',
    height: '20px',
    backgroundColor: '#2196F3',
    borderRadius: '50%',
    transform: 'translate(-50%, -50%)',
    cursor: 'pointer',
  });

  const updateScale = (el) => {
    if (!el?.parentElement) return;
    const mediaW = imageWidth.value || el.clientWidth || 1;
    const containerWidth = el.parentElement.clientWidth - 2 * borderWidth.value * scale.value;
    scale.value = containerWidth > 0 ? containerWidth / mediaW : 1;
  };

  const onImageLoad = (event) => {
    const img = event.target;
    imageWidth.value = img.naturalWidth;
    imageHeight.value = img.naturalHeight;
    updateScale(img);
  };

  const onVideoMeta = () => {
    const v = videoEl.value;
    if (!v) return;
    duration.value = v.duration || 0;
    imageWidth.value = v.videoWidth;
    imageHeight.value = v.videoHeight;
    updateScale(v);
    emitCalibration();
  };

  const onSeeked = () => {
    if (videoEl.value) {
      currentTime.value = videoEl.value.currentTime;
    }
  };

  const onSeekInput = () => {
    const v = videoEl.value;
    if (!v) return;
    v.currentTime = currentTime.value;
  };

  const formatTime = (sec) => {
    const s = Math.max(0, Number(sec) || 0);
    const m = Math.floor(s / 60);
    const r = Math.floor(s % 60);
    return `${m}:${String(r).padStart(2, '0')}`;
  };

  const getActualCoordinates = () => {
    const w = imageWidth.value;
    const h = imageHeight.value;
    if (!w || !h) return [];
    return points.value.map((point) => ({
      x: Math.round((point.x / 100) * (w + 2 * borderWidth.value)),
      y: Math.round((point.y / 100) * (h + 2 * borderWidth.value)),
    }));
  };

  const emitCalibration = () => {
    const payload = {
      keyframes: keyframes.value.map((kf) => ({
        frame: kf.frame,
        time: kf.time,
        points: kf.points,
      })),
    };
    emit('update:calibration', payload);
    if (payload.keyframes.length === 1) {
      emit('update:points', payload.keyframes[0].points);
    } else if (payload.keyframes.length > 1) {
      emit('update:points', payload);
    }
  };

  const saveKeyframe = () => {
    const pts = getActualCoordinates();
    if (pts.length !== 4) return;
    const time = videoEl.value ? videoEl.value.currentTime : currentTime.value;
    const frame = Math.round(time * assumedFps.value);
    const existing = keyframes.value.findIndex((k) => k.frame === frame);
    const entry = { frame, time, points: pts };
    if (existing >= 0) {
      keyframes.value[existing] = entry;
    } else {
      keyframes.value.push(entry);
    }
    keyframes.value.sort((a, b) => a.frame - b.frame);
    emitCalibration();
  };

  const removeKeyframe = (frame) => {
    keyframes.value = keyframes.value.filter((k) => k.frame !== frame);
    emitCalibration();
  };

  const jumpToKeyframe = (kf) => {
    currentTime.value = kf.time;
    if (videoEl.value) {
      videoEl.value.currentTime = kf.time;
    }
    // restore percentage points approximately from pixel coords for editing
    const w = imageWidth.value + 2 * borderWidth.value;
    const h = imageHeight.value + 2 * borderWidth.value;
    if (w > 0 && h > 0 && kf.points?.length === 4) {
      points.value = kf.points.map((p) => ({
        x: (p.x / w) * 100,
        y: (p.y / h) * 100,
      }));
    }
  };

  const loadNearestKeyframePoints = () => {
    if (!keyframes.value.length) return;
    const frame = currentFrame.value;
    let best = keyframes.value[0];
    let bestDist = Math.abs(best.frame - frame);
    for (const kf of keyframes.value) {
      const d = Math.abs(kf.frame - frame);
      if (d < bestDist) {
        best = kf;
        bestDist = d;
      }
    }
    jumpToKeyframe(best);
  };

  const startDrag = (index, event) => {
    isDragging.value = true;
    dragIndex.value = index;
    const wrapper = document.querySelector('.frame-selector .image-container');
    if (!wrapper) return;
    const rect = wrapper.getBoundingClientRect();
    const point = points.value[index];
    offsetX.value = event.clientX - rect.left - (point.x / 100) * rect.width;
    offsetY.value = event.clientY - rect.top - (point.y / 100) * rect.height;
  };

  const handleDrag = (event) => {
    if (!isDragging.value) return;
    const wrapper = document.querySelector('.frame-selector .image-container');
    if (!wrapper) return;
    const rect = wrapper.getBoundingClientRect();
    const x = ((event.clientX - rect.left - offsetX.value) / rect.width) * 100;
    const y = ((event.clientY - rect.top - offsetY.value) / rect.height) * 100;
    points.value[dragIndex.value] = {
      x: Math.max(0, Math.min(100, x)),
      y: Math.max(0, Math.min(100, y)),
    };
  };

  const stopDrag = () => {
    if (!isDragging.value) return;
    isDragging.value = false;
    dragIndex.value = -1;
    const pts = getActualCoordinates();
    if (!props.videoUrl) {
      // legacy thumbnail mode: single keyframe at frame 0
      keyframes.value = [{ frame: 0, time: 0, points: pts }];
      emitCalibration();
      return;
    }
    const frame = currentFrame.value;
    const idx = keyframes.value.findIndex((k) => k.frame === frame);
    if (idx >= 0) {
      keyframes.value[idx] = {
        frame,
        time: currentTime.value,
        points: pts,
      };
      emitCalibration();
    }
  };

  const updateWrapperStyle = () => {
    emit('update:borderWidth', borderWidth.value);
  };

  watch(
    () => props.videoUrl || props.thumbUrl,
    () => {
      keyframes.value = [];
      points.value = [
        { x: 20, y: 20 },
        { x: 80, y: 20 },
        { x: 80, y: 80 },
        { x: 20, y: 80 },
      ];
      currentTime.value = 0;
      emitCalibration();
    },
  );

  onMounted(() => {
    document.addEventListener('mousemove', handleDrag);
    document.addEventListener('mouseup', stopDrag);
  });

  onBeforeUnmount(() => {
    document.removeEventListener('mousemove', handleDrag);
    document.removeEventListener('mouseup', stopDrag);
  });
</script>

<style scoped>
  .frame-selector {
    max-width: 100%;
    margin-top: 12px;
  }
  .image {
    display: block;
    max-width: 100%;
    height: auto;
  }
  .control-panel {
    margin-top: 12px;
  }
  .time-row,
  .btn-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-top: 6px;
  }
  .hint {
    margin: 8px 0 0;
    font-size: 12px;
    color: #666;
  }
  .hint.warn {
    color: #d48806;
  }
  .kf-list {
    list-style: none;
    padding: 0;
    margin: 8px 0 0;
  }
  .kf-list li {
    display: flex;
    justify-content: space-between;
    padding: 4px 0;
    border-bottom: 1px solid #f0f0f0;
  }
  .link {
    border: none;
    background: none;
    color: #1677ff;
    cursor: pointer;
    padding: 0;
  }
  .link.danger {
    color: #cf1322;
  }
  .foot-line {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
  }
  .foot-line polygon {
    fill: none;
    stroke: #2196F3;
    stroke-width: 0.3;
    stroke-dasharray: 1 1;
  }
  .primary-btn {
    background: #1677ff;
    color: #fff;
    border: none;
    border-radius: 4px;
    padding: 4px 12px;
    cursor: pointer;
  }
  .secondary-btn {
    background: #fff;
    color: #1677ff;
    border: 1px solid #1677ff;
    border-radius: 4px;
    padding: 4px 12px;
    cursor: pointer;
  }
</style>
