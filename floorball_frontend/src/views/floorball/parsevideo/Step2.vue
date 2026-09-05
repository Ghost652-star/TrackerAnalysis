<template>
  <div>
    <div class="w-120 m-auto step2class">
      <Descriptions :column="1" class="mt-5 w-120 m-auto">
        <Descriptions.Item label="视频处理中">
          <Progress
            :percent="totalProgress"
            size="default"
            :status="totalProgress === 100 ? 'success' : 'active'"
            :format="() => `${totalProgress.toFixed(2)}%`"
            type="line"
          />
        </Descriptions.Item>
        <Descriptions.Item label="当前阶段">{{ processingStage }}</Descriptions.Item>
      </Descriptions>
    </div>
  </div>
</template>
<script lang="ts" setup>
  import { Progress, Descriptions } from 'ant-design-vue';
  import { ref, onMounted, computed, onUnmounted } from 'vue';
  import { useMessage } from '@/hooks/web/useMessage';

  const { createMessage } = useMessage();

  // 三个处理阶段的进度百分比（0-100）
  const progressStatus = ref({
    addingBorders: 0, // 加边框
    cropping: 0, // 裁剪
    processing: 0, // 模型推理
  });
  const processingStage = ref('正在准备视频');

  const isProcessing = ref(true);
  const showResultDialog = ref(false);

  // 总进度 = 加边框(10%) + 裁剪(20%) + 模型推理(70%)
  const totalProgress = computed(() => {
    return (
      progressStatus.value.addingBorders * 0.1 +
      progressStatus.value.cropping * 0.2 +
      progressStatus.value.processing * 0.7
    );
  });

  // 添加动画ID存储对象
  const animationIds = {
    addingBorders: null as number | null,
    cropping: null as number | null,
    processing: null as number | null,
  };

  // Function to smoothly update progress bar value
  function updateProgressBar(
    progressType: 'addingBorders' | 'cropping' | 'processing',
    targetValue: number,
  ) {
    // 如果目标值相同则直接返回
    if (targetValue === progressStatus.value[progressType]) return;

    // 取消进行中的动画
    if (animationIds[progressType]) {
      cancelAnimationFrame(animationIds[progressType]);
    }

    const startValue = progressStatus.value[progressType];
    const startTime = Date.now();
    const duration = 1000; // 动画持续时间500毫秒

    const animate = () => {
      const elapsed = Date.now() - startTime;
      const progress = Math.min(elapsed / duration, 1);
      const currentValue = startValue + (targetValue - startValue) * progress;

      progressStatus.value[progressType] = currentValue;

      if (progress < 1) {
        animationIds[progressType] = requestAnimationFrame(animate);
      } else {
        animationIds[progressType] = null;
      }
    };

    animationIds[progressType] = requestAnimationFrame(animate);
  }

  const emit = defineEmits(['next', 'prev', 'send-team-data']);
  const props = defineProps({
    taskId: {
      type: String,
      default: '',
    },
    borderWidth: {
      type: Number,
      default: 0,
    },
  });

  const checkTaskStatus = async () => {
    // 查询任务状态
    const response = await fetch(`/api/status/${props.taskId}`);
    if (!response.ok) {
      throw new Error('查询任务状态失败');
    }
    const data = await response.json();
    return data;
  };

  function isVideoAnalysisDone(status: string) {
    return (
      status === 'awaiting_matching' ||
      status === 'completed' ||
      status === 'generating_report' ||
      status.startsWith('generating ')
    );
  }

  function finishVideoAnalysis(interval?: ReturnType<typeof setInterval>) {
    isProcessing.value = false;
    showResultDialog.value = true;
    updateProgressBar('addingBorders', 100);
    updateProgressBar('cropping', 100);
    updateProgressBar('processing', 100);
    if (interval) {
      clearInterval(interval);
    }
    emit('next');
  }

  async function handleStatusResponse(response: {
    status: string;
    progress?: number;
    error?: string;
  }) {
    if (isVideoAnalysisDone(response.status)) {
      finishVideoAnalysis();
      return true;
    }
    if (response.status === 'failed' || response.status === 'report_failed') {
      isProcessing.value = false;
      createMessage.error(response.error || '视频分析失败，请查看后端日志或联系管理员');
      return true;
    }

    switch (response.status) {
      case 'Adding borders to frames':
        updateProgressBar('addingBorders', response.progress ?? 0);
        processingStage.value = '正在进行镜头去畸变和视频预处理';
        break;
      case 'cropping':
        updateProgressBar('addingBorders', 100);
        updateProgressBar('cropping', response.progress ?? 0);
        processingStage.value = '正在生成场内球场范围';
        break;
      case 'camera_motion':
        updateProgressBar('addingBorders', 100);
        updateProgressBar('cropping', response.progress ?? 0);
        processingStage.value = '正在追踪相机移动并更新球场映射';
        break;
      case 'processing':
      case 'tracking':
        updateProgressBar('cropping', 100);
        updateProgressBar('processing', response.progress ?? 0);
        processingStage.value = '正在进行 GPU 球员跟踪';
        break;
      case 'postprocessing':
        updateProgressBar('addingBorders', 100);
        updateProgressBar('cropping', 100);
        updateProgressBar('processing', 98);
        processingStage.value = '正在整理轨迹和场地坐标';
        break;
      case 'awaiting_matching':
        updateProgressBar('addingBorders', 100);
        updateProgressBar('cropping', 100);
        updateProgressBar('processing', 100);
        processingStage.value = '视频追踪完成，等待人工配对本场球员';
        break;
      default:
        break;
    }
    return false;
  }

  // 修改任务完成时的进度更新
  // 轮询任务状态：先立即查一次，之后每 ~1 秒查一次
  const pollTaskStatus = async () => {
    if (props.taskId === ' ') return;

    try {
      const initial = await checkTaskStatus();
      if (await handleStatusResponse(initial)) {
        return;
      }
    } catch (error) {
      console.error('查询任务状态失败:', error);
    }

    const interval = setInterval(async () => {
      try {
        const response = await checkTaskStatus();
        if (await handleStatusResponse(response)) {
          clearInterval(interval);
        }
      } catch (error) {
        console.error('查询任务状态失败:', error);
      }
    }, 1050);
  };
  onMounted(() => {
    pollTaskStatus();
  });
  // 组件卸载时清理动画
  onUnmounted(() => {
    Object.keys(animationIds).forEach((key) => {
      const id = animationIds[key as keyof typeof animationIds];
      if (id) {
        cancelAnimationFrame(id);
      }
    });
  });
</script>

<style scoped>
  .progress-container {
    width: 80%; /* Set to any percentage or pixel value */
    max-width: 500px; /* Optional max-width to control the maximum size */
  }

  .step2class {
    width: 80%;
    height: auto;
    text-align: center;
  }
</style>
