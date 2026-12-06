<template>
  <PageWrapper contentBackground contentClass="p-0">
    <!-- 简洁标题 -->
    <div class="page-header">
      <Icon icon="mdi:basketball" :size="28" class="header-icon" />
      <div>
        <h2 class="header-title">球场智瞳</h2>
        <p class="header-subtitle">基于 AI 的软式曲棍球智能分析系统</p>
      </div>
    </div>

    <!-- 步骤条 -->
    <div class="step-form-form">
      <Steps :current="currentStep">
        <Steps.Step title="上传视频">
          <template #icon>
            <Icon icon="mdi:upload" :size="18" />
          </template>
        </Steps.Step>
        <Steps.Step title="分析视频">
          <template #icon>
            <Icon icon="mdi:chart-line" :size="18" />
          </template>
        </Steps.Step>
        <Steps.Step title="人工校正（可选）">
          <template #icon>
            <Icon icon="mdi:pencil-edit-outline" :size="18" />
          </template>
        </Steps.Step>
        <Steps.Step title="下载报告">
          <template #icon>
            <Icon icon="mdi:file-download-outline" :size="18" />
          </template>
        </Steps.Step>
      </Steps>
    </div>

    <div class="step-content mt-5">
      <!-- Step 1 -->
      <Step1
        @next="onStep1Next"
        v-show="currentStep === 0"
        @task-id="onTaskIdChange"
        @border-width="onBorderWidthChange"
      />

      <!-- Step 2 -->
      <Step2
        @prev="onStepPrev"
        @next="onStep2Next"
        v-show="currentStep === 1"
        v-if="stepsState.isStep2Initialized"
        :task-id="taskId"
        :border-width="borderWidth"
        @send-team-data="onTeamDataReceived"
      />

      <!-- Step 3 -->
      <Step3
        v-show="currentStep === 2"
        @redo="onRedo"
        @next="onStep3Next"
        v-if="stepsState.isStep3Initialized"
        :task-id="taskId"
        :choosedTeamData="selectedTeamData"
      />

      <!-- Step 4 -->
      <Step4 v-show="currentStep === 3" v-if="stepsState.isStep4Initialized" :task-id="taskId" />
    </div>
  </PageWrapper>
</template>

<script lang="ts" setup>
  import { ref, reactive, onMounted } from 'vue';
  import { useRoute, useRouter } from 'vue-router';
  import Step1 from './Step1.vue';
  import Step2 from './Step2.vue';
  import Step3 from './Step3.vue';
  import Step4 from './Step4.vue';
  import { PageWrapper } from '@/components/Page';
  import { Steps } from 'ant-design-vue';
  import Icon from '@/components/Icon/Icon.vue';

  defineOptions({ name: 'FormStepPage' });

  const route = useRoute();
  const router = useRouter();

  // 当前步骤索引（从 0 开始）
  const currentStep = ref(0);

  // Task and team data
  const taskId = ref('');
  const selectedTeamData = ref<any[]>([]);

  // Step states for conditional rendering
  const stepsState = reactive({
    isStep2Initialized: false,
    isStep3Initialized: false,
    isStep4Initialized: false,
  });

  // Border width for styling
  const borderWidth = ref(0);

  function applyStepState(step: number) {
    currentStep.value = step;
    stepsState.isStep2Initialized = step === 1;
    stepsState.isStep3Initialized = step === 2;
    stepsState.isStep4Initialized = step === 3;
  }

  function updateRouteQuery() {
    const query: Record<string, string> = {};
    if (taskId.value) {
      query.taskId = taskId.value;
    }
    if (currentStep.value > 0) {
      query.step = String(currentStep.value);
    }
    router.replace({ path: route.path, query });
  }

  async function fetchTaskStatus(id: string) {
    const response = await fetch(`/api/status/${id}`);
    if (!response.ok) return null;
    return response.json();
  }

  function isVideoAnalysisDone(status: string) {
    return (
      status === 'awaiting_matching' ||
      status === 'completed' ||
      status === 'generating_report' ||
      status.startsWith('generating ')
    );
  }

  async function resolveStepForTask(id: string, requestedStep?: number) {
    const status = await fetchTaskStatus(id);
    if (!status) {
      return requestedStep && requestedStep > 0 ? requestedStep : 0;
    }

    const videoDone = isVideoAnalysisDone(status.status);
    const motProcessing =
      !videoDone && !['failed', 'report_failed'].includes(status.status);

    if (requestedStep !== undefined && !Number.isNaN(requestedStep)) {
      if (requestedStep >= 2 && motProcessing) {
        return 1;
      }
      if (videoDone && requestedStep < 2) {
        return 2;
      }
      return requestedStep;
    }

    if (videoDone) {
      return 2;
    }
    if (status.status === 'failed' || status.status === 'report_failed') {
      return 1;
    }
    return 1;
  }

  // 从 URL 参数恢复会话（taskId + 步骤），用于刷新后回到之前的进度
  async function restoreSession() {
    const queryTaskId = typeof route.query.taskId === 'string' ? route.query.taskId : '';
    const queryStep =
      typeof route.query.step === 'string' ? Number.parseInt(route.query.step, 10) : Number.NaN;

    if (!queryTaskId) {
      return;
    }

    taskId.value = queryTaskId;
    const step = await resolveStepForTask(
      queryTaskId,
      Number.isNaN(queryStep) ? undefined : queryStep,
    );
    applyStepState(step);
    updateRouteQuery();
  }

  onMounted(() => {
    restoreSession();
  });

  // Step 1 next button handler
  function onStep1Next() {
    applyStepState(1);
    updateRouteQuery();
  }

  // Previous step button handler
  function onStepPrev() {
    applyStepState(currentStep.value - 1);
    updateRouteQuery();
  }

  // Step 2 next button handler
  function onStep2Next() {
    applyStepState(2);
    updateRouteQuery();
  }

  function onStep3Next() {
    applyStepState(3);
    updateRouteQuery();
  }

  // Redo button handler
  function onRedo() {
    taskId.value = '';
    selectedTeamData.value = [];
    applyStepState(0);
    updateRouteQuery();
  }

  // Task ID change handler
  function onTaskIdChange(newTaskId: string) {
    taskId.value = newTaskId;
    updateRouteQuery();
  }

  // Border width change handler
  const onBorderWidthChange = (newBorderWidth: number) => {
    borderWidth.value = newBorderWidth;
  };

  // Team data received handler
  const onTeamDataReceived = (teamData: any) => {
    selectedTeamData.value = teamData;
    console.log('Received team data:', teamData);
  };
</script>

<style lang="less" scoped>
  .page-header {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 20px 24px;
    margin-bottom: 8px;
  }

  .header-icon {
    color: #ee6c4d;
    flex-shrink: 0;
  }

  .header-title {
    margin: 0;
    font-size: 22px;
    font-weight: 700;
    color: @text-color-base;
  }

  .header-subtitle {
    margin: 2px 0 0;
    font-size: 13px;
    color: @text-color-secondary;
  }

  .step-form-form {
    width: 750px;
    margin: 0 auto;
    padding: 8px 0;
  }

  .step-content {
    padding: 24px;
    background-color: @component-background;
    border-radius: 8px;
  }
</style>
