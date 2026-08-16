<template>
  <div class="frame-selector">
    <div class="calibration-workspace">
      <div class="calibration-canvas">
        <div class="image-container" :style="imageWrapperStyle" @click="addExclusionPoint">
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
          <img v-else :src="thumbUrl" class="image" @load="onImageLoad" ref="image" />
          <div class="annotation-box" :style="annotationBoxStyle">
            <div
              v-for="(point, index) in points"
              :key="index"
              class="control-point"
              :style="pointStyle(point)"
              @mousedown.stop="startDrag(index, $event)"
            ></div>
            <span
              v-for="point in points"
              :key="`${point.id}-label`"
              class="point-label"
              :style="pointLabelStyle(point)"
            >
              {{ point.label }}
            </span>
          </div>
          <svg class="foot-line" :viewBox="`0 0 100 100`" preserveAspectRatio="none">
            <polygon :points="polygonPoints" />
            <polygon
              v-for="(zone, index) in exclusionZones"
              :key="`exclusion-${index}`"
              class="exclusion-polygon"
              :points="exclusionPolygonPoints(zone)"
            />
            <polyline
              v-if="draftExclusionZone.length"
              class="exclusion-draft"
              :points="exclusionPolygonPoints(draftExclusionZone)"
            />
          </svg>
        </div>
      </div>

      <aside class="calibration-controls">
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
          <p class="hint"
            >拖动可见地标到对应球场线；每组必须保留四个角点，并建议使用 8–12
            个点。镜头移动时请再保存一组关键帧。</p
          >
          <ul class="kf-list" v-if="keyframes.length">
            <li v-for="kf in keyframes" :key="kf.frame">
              <button type="button" class="link" @click="jumpToKeyframe(kf)">
                {{ formatTime(kf.time) }}（帧 {{ kf.frame }}）
              </button>
              <button type="button" class="link danger" @click="removeKeyframe(kf.frame)"
                >删除</button
              >
            </li>
          </ul>
          <p v-else class="hint warn">尚未保存关键帧，请调整四角后点击「保存当前关键帧」。</p>
        </div>

        <div class="control-panel">
          <label>边框宽度 (px): </label>
          <input type="number" v-model.number="borderWidth" min="0" @input="updateWrapperStyle" />
        </div>
        <div class="control-panel landmark-panel">
          <label>参与标定的地标（{{ activePointIds.length }}/12）</label>
          <div class="landmark-list">
            <label v-for="point in points" :key="point.id">
              <input
                v-model="activePointIds"
                type="checkbox"
                :value="point.id"
                :disabled="cornerIds.includes(point.id)"
                @change="resetKeyframesForLandmarkChange"
              />
              {{ point.label }}
            </label>
          </div>
          <p class="hint"
            >四个场地角点必须保留；不清楚或被遮挡的可选点请取消，避免错误点影响标定。</p
          >
        </div>
        <div class="control-panel exclusion-panel">
          <label>场外屏蔽区</label>
          <div class="btn-row">
            <button
              type="button"
              class="secondary-btn"
              :disabled="isDrawingExclusionZone"
              @click="startExclusionZone"
              >新增屏蔽区</button
            >
            <button
              v-if="isDrawingExclusionZone"
              type="button"
              class="primary-btn"
              @click="finishExclusionZone"
              >完成当前区域（至少 3 点）</button
            >
          </div>
          <p v-if="isDrawingExclusionZone" class="hint warn"
            >请在画面内依次点击区域边界；完成后点击“完成当前区域”。</p
          >
          <ul v-if="exclusionZones.length" class="kf-list">
            <li v-for="(zone, index) in exclusionZones" :key="`zone-${index}`">
              <span>屏蔽区 {{ index + 1 }}（{{ zone.length }} 点）</span>
              <button type="button" class="link danger" @click="removeExclusionZone(index)"
                >删除</button
              >
            </li>
          </ul>
          <p v-else class="hint"
            >例如圈出替补席、记录台、篮架立柱或摄影区。屏蔽区内的人不会进入追踪数据。</p
          >
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup>
  import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue';

  const emit = defineEmits([
    'update:borderWidth',
    'update:points',
    'update:calibration',
    'update:exclusion-zones',
  ]);
  const cornerIds = ['top_left', 'top_right', 'bottom_right', 'bottom_left'];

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

  const createDefaultPoints = () => [
    { id: 'top_left', label: '左上角', court_x: 0, court_y: 0, x: 20, y: 20 },
    { id: 'top_right', label: '右上角', court_x: 1, court_y: 0, x: 80, y: 20 },
    { id: 'bottom_right', label: '右下角', court_x: 1, court_y: 1, x: 80, y: 80 },
    { id: 'bottom_left', label: '左下角', court_x: 0, court_y: 1, x: 20, y: 80 },
    { id: 'top_mid', label: '上边中点', court_x: 0.5, court_y: 0, x: 50, y: 20 },
    { id: 'bottom_mid', label: '下边中点', court_x: 0.5, court_y: 1, x: 50, y: 80 },
    { id: 'center', label: '中心点', court_x: 0.5, court_y: 0.5, x: 50, y: 50 },
    {
      id: 'left_lane_top',
      label: '左罚球区上角',
      court_x: 5.8 / 28,
      court_y: 5.05 / 15,
      x: 32,
      y: 36,
    },
    {
      id: 'left_lane_bottom',
      label: '左罚球区下角',
      court_x: 5.8 / 28,
      court_y: 9.95 / 15,
      x: 32,
      y: 64,
    },
    {
      id: 'right_lane_top',
      label: '右罚球区上角',
      court_x: 22.2 / 28,
      court_y: 5.05 / 15,
      x: 68,
      y: 36,
    },
    {
      id: 'right_lane_bottom',
      label: '右罚球区下角',
      court_x: 22.2 / 28,
      court_y: 9.95 / 15,
      x: 68,
      y: 64,
    },
    {
      id: 'center_circle_top',
      label: '中圈上点',
      court_x: 0.5,
      court_y: (7.5 - 1.8) / 15,
      x: 50,
      y: 40,
    },
  ];
  const points = ref(createDefaultPoints());
  const exclusionZones = ref([]);
  const draftExclusionZone = ref([]);
  const isDrawingExclusionZone = ref(false);
  const activePointIds = ref(createDefaultPoints().map((point) => point.id));
  const isDragging = ref(false);
  const dragIndex = ref(-1);
  const offsetX = ref(0);
  const offsetY = ref(0);
  const scale = ref(1);

  const currentFrame = computed(() => Math.round(currentTime.value * assumedFps.value));

  const polygonPoints = computed(() =>
    ['top_left', 'top_right', 'bottom_right', 'bottom_left']
      .map((id) => points.value.find((point) => point.id === id))
      .filter(Boolean)
      .map((point) => `${point.x},${point.y}`)
      .join(' '),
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

  const pointLabelStyle = (point) => ({
    left: `${point.x}%`,
    top: `${point.y}%`,
  });

  const exclusionPolygonPoints = (zone) => zone.map((point) => `${point.x},${point.y}`).join(' ');

  const emitExclusionZones = () => {
    const w = imageWidth.value;
    const h = imageHeight.value;
    if (!w || !h) return;
    emit(
      'update:exclusion-zones',
      exclusionZones.value.map((zone) =>
        zone.map((point) => ({
          x: Math.round((point.x / 100) * w + borderWidth.value),
          y: Math.round((point.y / 100) * h + borderWidth.value),
        })),
      ),
    );
  };

  const startExclusionZone = () => {
    draftExclusionZone.value = [];
    isDrawingExclusionZone.value = true;
  };

  const addExclusionPoint = (event) => {
    if (!isDrawingExclusionZone.value) return;
    const wrapper = document.querySelector('.frame-selector .image-container');
    if (!wrapper) return;
    const rect = wrapper.getBoundingClientRect();
    draftExclusionZone.value.push({
      x: Math.max(0, Math.min(100, ((event.clientX - rect.left) / rect.width) * 100)),
      y: Math.max(0, Math.min(100, ((event.clientY - rect.top) / rect.height) * 100)),
    });
  };

  const finishExclusionZone = () => {
    if (draftExclusionZone.value.length >= 3) {
      exclusionZones.value.push(draftExclusionZone.value);
      emitExclusionZones();
    }
    draftExclusionZone.value = [];
    isDrawingExclusionZone.value = false;
  };

  const removeExclusionZone = (index) => {
    exclusionZones.value.splice(index, 1);
    emitExclusionZones();
  };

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
    return points.value
      .filter((point) => activePointIds.value.includes(point.id))
      .map((point) => ({
        // 标点位于原始画面；处理端会先添加边框，因此明确加上边框偏移。
        // 旧逻辑按“含边框尺寸”缩放，会让四个场地角点发生比例偏移。
        ...point,
        x: Math.round((point.x / 100) * w + borderWidth.value),
        y: Math.round((point.y / 100) * h + borderWidth.value),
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
    if (pts.length < 8) return;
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
    const w = imageWidth.value;
    const h = imageHeight.value;
    if (w > 0 && h > 0 && kf.points?.length >= 4) {
      activePointIds.value = kf.points.map((point) => point.id);
      const savedById = Object.fromEntries(kf.points.map((point) => [point.id, point]));
      points.value = createDefaultPoints().map((defaultPoint) => {
        const saved = savedById[defaultPoint.id];
        if (!saved) return defaultPoint;
        return {
          ...defaultPoint,
          ...saved,
          x: ((saved.x - borderWidth.value) / w) * 100,
          y: ((saved.y - borderWidth.value) / h) * 100,
        };
      });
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
      ...points.value[dragIndex.value],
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
      points.value = createDefaultPoints();
      exclusionZones.value = [];
      draftExclusionZone.value = [];
      isDrawingExclusionZone.value = false;
      activePointIds.value = createDefaultPoints().map((point) => point.id);
      currentTime.value = 0;
      emitCalibration();
    },
  );

  const resetKeyframesForLandmarkChange = () => {
    // 所有关键帧必须使用相同地标集合；修改选择后要求重新保存关键帧。
    if (keyframes.value.length) {
      keyframes.value = [];
      emitCalibration();
    }
  };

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
    margin-top: 12px;
  }
  .calibration-workspace {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 360px;
    align-items: start;
    gap: 20px;
  }
  .calibration-canvas {
    min-width: 0;
    overflow: auto;
    max-height: 75vh;
    text-align: center;
  }
  .calibration-controls {
    max-height: 75vh;
    overflow-y: auto;
    padding: 0 4px 12px;
  }
  .image {
    display: block;
    max-width: 100%;
    max-height: 70vh;
    height: auto;
  }
  .control-panel {
    margin-top: 12px;
  }
  .point-label {
    position: absolute;
    margin: 12px 0 0 12px;
    color: #075985;
    font-size: 11px;
    font-weight: 600;
    pointer-events: none;
    white-space: nowrap;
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
    stroke: #2196f3;
    stroke-width: 0.3;
    stroke-dasharray: 1 1;
  }
  .foot-line .exclusion-polygon {
    fill: rgb(220 38 38 / 25%);
    stroke: #dc2626;
    stroke-width: 0.4;
  }
  .foot-line .exclusion-draft {
    fill: none;
    stroke: #dc2626;
    stroke-width: 0.4;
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
  .landmark-list {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 4px 12px;
    margin-top: 6px;
    font-size: 12px;
  }
  @media (max-width: 1100px) {
    .calibration-workspace {
      grid-template-columns: 1fr;
    }
    .calibration-controls {
      max-height: none;
      overflow: visible;
    }
  }
</style>
