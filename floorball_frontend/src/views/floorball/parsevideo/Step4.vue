<template>
  <div class="w-150 m-auto flex flex-col items-center space-y-4">
    <div v-if="reportFailed">
      <Alert
        type="error"
        message="分析报告生成失败，请查看后端日志或重新提交校正。"
        show-icon
      />
    </div>
    <div v-else-if="percent != 100">
      <Alert message="分析报告生成中，请耐心等待，分析完成后即可下载分析报告。" show-icon />
    </div>
    <Progress
      type="circle"
      :percent="percent"
      :status="reportFailed ? 'exception' : percent === 100 ? 'success' : 'active'"
      :format="() => (reportFailed ? '生成失败' : percent === 100 ? '分析完成' : `${percent.toFixed(2)}%`)"
    />
    <a-button type="primary" @click="handleDownload" :disabled="percent !== 100 || reportFailed">
      下载分析报告
    </a-button>
  </div>
</template>

<script lang="ts" setup>
  /**
   * Step4：报告下载步骤
   * 轮询报告生成状态 → 生成完成后提供 ZIP 下载
   */
  import { ref, onMounted, onUnmounted } from 'vue';
  import { Progress, Alert } from 'ant-design-vue';
  import { useMessage } from '@/hooks/web/useMessage';

  const props = defineProps<{
    taskId: string;
  }>();

  const { createMessage } = useMessage();
  const percent = ref(0);          // 报告生成进度（0-100）
  const reportFailed = ref(false);  // 报告生成是否失败
  let intervalId: ReturnType<typeof setInterval> | null = null;

  // 下载分析报告 ZIP（包含 Referee.md / Player.md / Team.md + 热力图等图片）
  async function handleDownload() {
    try {
      const response = await fetch(`/api/download/pdf/${props.taskId}`);
      if (!response.ok) {
        throw new Error('报告文件尚未生成或不存在');
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${props.taskId}_files.zip`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
    } catch (error) {
      createMessage.error(error instanceof Error ? error.message : '下载失败');
    }
  }

  const checkReportReady = async () => {
    const response = await fetch(`/api/report/ready/${props.taskId}`);
    if (response.ok) {
      return response.json();
    }

    // 兼容尚未重启的旧后端：用下载接口和任务状态判断
    if (response.status === 404) {
      const [statusRes, downloadRes] = await Promise.all([
        fetch(`/api/status/${props.taskId}`),
        fetch(`/api/download/pdf/${props.taskId}`, { method: 'HEAD' }),
      ]);
      const statusData = statusRes.ok ? await statusRes.json() : {};
      return {
        ready: downloadRes.ok,
        status: statusData.status,
        failed: !downloadRes.ok && statusData.status === 'report_failed',
      };
    }

    throw new Error('查询报告状态失败');
  };

  const pollReportStatus = async () => {
    if (!props.taskId) return;

    const totalDuration = 120;
    const updateInterval = 1000;
    const step = 99 / totalDuration;
    let errorCount = 0;

    intervalId = setInterval(async () => {
      try {
        const result = await checkReportReady();
        errorCount = 0;

        if (result.ready) {
          percent.value = 100;
          clearInterval(intervalId!);
          return;
        }

        if (result.failed) {
          reportFailed.value = true;
          clearInterval(intervalId!);
          return;
        }

        if (percent.value < 99) {
          percent.value = Math.min(percent.value + step, 99);
        }
      } catch (error) {
        errorCount += 1;
        console.error('查询报告状态失败:', error);
        if (errorCount >= 5) {
          createMessage.error('无法查询报告状态，请重启后端服务后刷新页面');
          clearInterval(intervalId!);
        }
      }
    }, updateInterval);
  };

  onMounted(() => {
    pollReportStatus();
  });

  onUnmounted(() => {
    if (intervalId) {
      clearInterval(intervalId);
    }
  });
</script>
