<template>
  <div class="step1">
    <div class="step1-form">
      <div class="upload-hint">
        <Icon icon="mdi:cloud-upload-outline" :size="36" class="upload-hint-icon" />
        <p>上传待分析的比赛视频</p>
        <span class="upload-formats">支持 MP4 / AVI / MOV / MKV / FLV / WMV</span>
      </div>
      <BasicUpload
        :maxSize="0"
        :maxNumber="1"
        @task-id="handleTaskIdChange"
        :accept="['mp4', 'avi', 'mov', 'mkv', 'flv', 'wmv']"
        @border-width="handleBorderWidthChange"
        :emptyHidePreview="true"
        :disabled="!isButtonDisabled"
      />
      <a-button
        type="primary"
        @click="onSubmit"
        class="submit-btn"
        :disabled="isButtonDisabled"
      >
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

  .submit-btn {
    margin-top: 20px;
    min-width: 120px;
    border-radius: 6px;
  }
</style>
