<template>
  <div class="step1">
    <div class="step1-form">
      <div class="upload-hint">
        <Icon icon="mdi:cloud-upload-outline" :size="36" class="upload-hint-icon" />
        <p>上传待分析的比赛视频</p>
        <span class="upload-formats">支持 MP4 / AVI / MOV / MKV / FLV / WMV</span>
      </div>
      <div class="camera-mode-picker">
        <div class="camera-mode-title">摄像模式</div>
        <a-radio-group v-model:value="cameraMode">
          <a-radio value="manual_keyframes"> 手动标定模式（固定或轻微移动机位） </a-radio>
          <a-radio value="follow_pan"> 自动跟随模式（同一机位左右跟随比赛） </a-radio>
        </a-radio-group>
        <p>
          {{
            cameraMode === 'follow_pan'
              ? '首次标定后系统会自动追踪场地背景移动；跟丢时可保存修正关键帧。'
              : '使用可见地标手动保存关键帧，适合摄像机基本固定的录像。'
          }}
        </p>
      </div>
      <BasicUpload
        :maxSize="0"
        :maxNumber="1"
        @task-id="handleTaskIdChange"
        :accept="['mp4', 'avi', 'mov', 'mkv', 'flv', 'wmv']"
        @border-width="handleBorderWidthChange"
        :emptyHidePreview="true"
        :disabled="!isButtonDisabled"
        :camera-mode="cameraMode"
      />
      <a-button type="primary" @click="onSubmit" class="submit-btn" :disabled="isButtonDisabled">
        下一步
      </a-button>
    </div>
  </div>
</template>

<script lang="ts" setup>
  import { BasicUpload } from '@/components/Upload';
  import Icon from '@/components/Icon/Icon.vue';
  import { ref } from 'vue';

  const emit = defineEmits(['next', 'task-id', 'borderWidth']);

  // Button disabled state
  const isButtonDisabled = ref(true);
  const cameraMode = ref<'manual_keyframes' | 'follow_pan'>('manual_keyframes');

  // Handle task ID change — upload succeeded, go to analysis step
  function handleTaskIdChange(receivedTaskId: string) {
    isButtonDisabled.value = false;
    emit('task-id', receivedTaskId);
    emit('next');
  }

  // Handle border width change
  const handleBorderWidthChange = (borderWidth: number) => {
    emit('borderWidth', borderWidth);
  };

  // Custom submit button click handler
  async function onSubmit() {
    emit('next');
  }
</script>

<style lang="less" scoped>
  .step1-form {
    width: 450px;
    margin: 0 auto;
    text-align: center;
  }

  .upload-hint {
    margin-bottom: 20px;

    &-icon {
      color: #ee6c4d;
      opacity: 0.7;
    }

    p {
      margin: 8px 0 4px;
      font-size: 15px;
      font-weight: 600;
      color: @text-color-base;
    }
  }

  .upload-formats {
    font-size: 12px;
    color: @text-color-secondary;
  }

  .camera-mode-picker {
    margin: 16px 0;
    padding: 12px;
    text-align: left;
    border: 1px solid #e5e7eb;
    border-radius: 6px;

    &-title {
      margin-bottom: 8px;
      font-weight: 600;
    }

    :deep(.ant-radio-wrapper) {
      display: block;
      margin: 6px 0;
    }

    p {
      margin: 8px 0 0;
      font-size: 12px;
      color: @text-color-secondary;
    }
  }

  .submit-btn {
    margin-top: 20px;
    min-width: 120px;
    border-radius: 6px;
  }
</style>
