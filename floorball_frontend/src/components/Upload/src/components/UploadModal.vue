<template>
  <BasicModal
    width="1400px"
    :title="t('component.upload.upload')"
    :okText="t('component.upload.save')"
    v-bind="$attrs"
    @register="register"
    @ok="handleOk"
    :closeFunc="handleCloseFunc"
    :maskClosable="false"
    :keyboard="false"
    class="upload-modal"
    :okButtonProps="getOkButtonProps"
    :cancelButtonProps="{ disabled: isUploadingRef }"
  >
    <template #centerFooter>
      <a-button
        @click="handleStartUpload"
        color="success"
        :disabled="!getIsSelectFile"
        :loading="isUploadingRef"
      >
        {{ getUploadBtnText }}
      </a-button>
    </template>

    <div class="upload-modal-toolbar">
      <Alert :message="getHelpText" type="info" banner class="upload-modal-toolbar__text" />

      <Upload
        :accept="getStringAccept"
        :multiple="multiple"
        :before-upload="beforeUpload"
        :show-upload-list="false"
        class="upload-modal-toolbar__btn"
      >
        <a-button type="primary">
          {{ t('component.upload.choose') }}
        </a-button>
      </Upload>
    </div>
    <FileList
      v-model:dataSource="fileListRef"
      :columns="columns"
      :actionColumn="actionColumn"
      :openDrag="fileListOpenDrag"
      :dragOptions="fileListDragOptions"
    />
    <div v-if="fileListRef && fileListRef.length > 0" class="camera-profile-picker">
      <label>关联比赛（必选）</label>
      <a-select
        v-model:value="selectedMatchId"
        placeholder="请选择本视频对应的已导入赛事"
      >
        <a-select-option v-for="match in matches" :key="match.matchId" :value="match.matchId">
          {{ match.matchDate || '未填写日期' }} · {{ match.teamAName }} {{ match.teamAScore }} : {{ match.teamBScore }} {{ match.teamBName }}
        </a-select-option>
      </a-select>
      <div class="period-picker">
        <label>视频所属节次</label>
        <a-select v-model:value="selectedPeriod" placeholder="请选择第一至第四节">
          <a-select-option v-for="period in [1, 2, 3, 4]" :key="period" :value="period">
            第{{ period }}节
          </a-select-option>
        </a-select>
        <span class="field-hint">官方技术统计仍是整场数据；热图、轨迹和跑动指标会归属到所选节次。</span>
      </div>
      <label>镜头标定配置（可选）</label>
      <a-select
        v-model:value="selectedCameraId"
        allow-clear
        placeholder="未标定时保持原始画面；固定机位可选择已生成的配置"
      >
        <a-select-option
          v-for="profile in cameraProfiles"
          :key="profile.camera_id"
          :value="profile.camera_id"
        >
          {{ profile.camera_id }}（{{ profile.image_size?.[0] }}×{{ profile.image_size?.[1] }}，误差
          {{ Number(profile.rms_error_px || 0).toFixed(2) }}px）
        </a-select-option>
      </a-select>
    </div>
    <div v-if="fileListRef && fileListRef.length > 0">
      <FrameSelector
        :thumbUrl="fileListRef[0]['thumbUrl']"
        :videoUrl="videoObjectUrl"
        :camera-mode="cameraMode"
        @update:border-width="handleUpdateBorderWidth"
        @update:points="handleUpdatePoints"
        @update:calibration="handleUpdateCalibration"
        @update:exclusion-zones="handleUpdateExclusionZones"
      />
      <div class="calibration-quality">
        <a-button
          size="small"
          :disabled="!calibration.keyframes?.length"
          @click="checkCalibrationQuality"
        >
          检查场地标定质量
        </a-button>
        <span
          v-if="calibrationQuality"
          :class="calibrationQuality.grade === 'good' ? 'quality-good' : 'quality-warning'"
        >
          {{ calibrationQuality.message }}
          <template v-if="calibrationQuality.keyframes?.[0]?.mean_error_m !== null">
            （{{ calibrationQuality.keyframes?.[0]?.inlier_count }}/{{
              calibrationQuality.keyframes?.[0]?.point_count
            }}
            内点，平均误差 {{ calibrationQuality.keyframes?.[0]?.mean_error_m }}m）
          </template>
        </span>
      </div>
    </div>
  </BasicModal>
</template>
<script lang="ts" setup>
  import { ref, toRefs, unref, computed, PropType, onBeforeUnmount, onMounted } from 'vue';
  import { Upload, Alert, Select as ASelect, SelectOption as ASelectOption } from 'ant-design-vue';
  import { BasicModal, useModalInner } from '@/components/Modal';
  // hooks
  import { useUploadType } from '../hooks/useUpload';
  import { useMessage } from '@/hooks/web/useMessage';
  //   types
  import { FileItem, UploadResultStatus } from '../types/typing';
  import { handleFnKey, basicProps } from '../props';
  import { createTableColumns, createActionColumn } from './data';
  // utils
  import { checkImgType, getBase64WithFile, checkVideoType, getVideoThumbnail } from '../helper';
  import { buildUUID } from '@/utils/uuid';
  import FileList from './FileList.vue';
  import { useI18n } from '@/hooks/web/useI18n';

  import FrameSelector from '@/components/frameselector/FrameSelector.vue';

  const borderWidth = ref(0);
  const coordinates = ref<any>([
    { x: 20, y: 20 },
    { x: 80, y: 20 },
    { x: 80, y: 80 },
    { x: 20, y: 80 },
  ]);
  const calibration = ref<{ keyframes: any[] }>({ keyframes: [] });
  const exclusionZones = ref<any[][]>([]);
  const videoObjectUrl = ref('');
  const cameraProfiles = ref<any[]>([]);
  const selectedCameraId = ref<string | undefined>();
  const calibrationQuality = ref<any>(null);
  const matches = ref<any[]>([]);
  const selectedMatchId = ref<number | undefined>();
  const selectedPeriod = ref<number | undefined>();

  onMounted(async () => {
    try {
      const response = await fetch('/api/camera-profiles');
      if (!response.ok) return;
      const data = await response.json();
      cameraProfiles.value = Array.isArray(data.profiles) ? data.profiles : [];
    } catch {
      // 后端尚未升级或暂时不可用时，上传功能仍应保持可用。
      cameraProfiles.value = [];
    }
    try {
      const response = await fetch('/api/matches');
      if (!response.ok) return;
      const data = await response.json();
      matches.value = Array.isArray(data.matches) ? data.matches : [];
    } catch {
      matches.value = [];
    }
  });

  function revokeVideoUrl() {
    if (videoObjectUrl.value) {
      URL.revokeObjectURL(videoObjectUrl.value);
      videoObjectUrl.value = '';
    }
  }

  onBeforeUnmount(() => {
    revokeVideoUrl();
  });
  const props = defineProps({
    ...basicProps,
    previewFileList: {
      type: Array as PropType<string[] | any[]>,
      default: () => [],
    },
  });

  const emit = defineEmits(['change', 'register', 'delete', 'taskId', 'borderWidth']);

  const columns = createTableColumns();
  const actionColumn = createActionColumn(handleRemove);

  // 是否正在上传
  const isUploadingRef = ref(false);
  const fileListRef = ref<FileItem[]>([]);
  const { accept, helpText, maxNumber, maxSize } = toRefs(props);

  const { t } = useI18n();
  const [register, { closeModal }] = useModalInner();

  const { getStringAccept, getHelpText } = useUploadType({
    acceptRef: accept,
    helpTextRef: helpText,
    maxNumberRef: maxNumber,
    maxSizeRef: maxSize,
  });

  const { createMessage } = useMessage();

  const getIsSelectFile = computed(() => {
    return (
      fileListRef.value.length > 0 &&
      !fileListRef.value.every((item) => item.status === UploadResultStatus.SUCCESS)
    );
  });

  const getOkButtonProps = computed(() => {
    const someSuccess = fileListRef.value.some(
      (item) => item.status === UploadResultStatus.SUCCESS,
    );
    return {
      disabled: isUploadingRef.value || fileListRef.value.length === 0 || !someSuccess,
    };
  });

  const getUploadBtnText = computed(() => {
    const someError = fileListRef.value.some((item) => item.status === UploadResultStatus.ERROR);
    return isUploadingRef.value
      ? t('component.upload.uploading')
      : someError
        ? t('component.upload.reUploadFailed')
        : t('component.upload.startUpload');
  });

  function handleUpdateBorderWidth(val: any) {
    borderWidth.value = val;
    emit('borderWidth', val);
  }

  function handleUpdatePoints(val: any) {
    coordinates.value = val;
  }

  function handleUpdateCalibration(val: { keyframes: any[] }) {
    calibration.value = val || { keyframes: [] };
    calibrationQuality.value = null;
    if (val?.keyframes?.length) {
      coordinates.value = val;
    }
  }

  function handleUpdateExclusionZones(val: any[][]) {
    exclusionZones.value = Array.isArray(val) ? val : [];
  }

  async function checkCalibrationQuality() {
    try {
      const response = await fetch('/api/calibration/quality', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(calibration.value),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || '质量检查失败');
      calibrationQuality.value = result;
    } catch (error: any) {
      createMessage.warning(error?.message || '标定质量检查失败');
    }
  }

  // 上传前校验
  function beforeUpload(file: File) {
    const { size, name } = file;
    const { maxSize } = props;
    // 设置最大值，则判断
    if (maxSize && file.size / 1024 / 1024 >= maxSize) {
      createMessage.error(t('component.upload.maxSizeMultiple', [maxSize]));
      return false;
    }
    const commonItem = {
      uuid: buildUUID(),
      file,
      size,
      name,
      percent: 0,
      type: name.split('.').pop(),
    };
    // 生成图片缩略图
    if (checkImgType(file)) {
      // beforeUpload，如果异步会调用自带上传方法
      // file.thumbUrl = await getBase64(file);
      getBase64WithFile(file).then(({ result: thumbUrl }) => {
        fileListRef.value = [
          ...unref(fileListRef),
          {
            thumbUrl,
            ...commonItem,
          },
        ];
      });
    } else if (checkVideoType(file)) {
      revokeVideoUrl();
      videoObjectUrl.value = URL.createObjectURL(file);
      calibration.value = { keyframes: [] };
      getVideoThumbnail(file).then(({ result: thumbUrl }) => {
        fileListRef.value = [
          ...unref(fileListRef),
          {
            thumbUrl,
            ...commonItem,
          },
        ];
      });
    } else {
      fileListRef.value = [...unref(fileListRef), commonItem];
    }
    return false;
  }

  // 删除
  function handleRemove(obj: Record<handleFnKey, any>) {
    let { record = {}, uidKey = 'uid' } = obj;
    const index = fileListRef.value.findIndex((item) => item[uidKey] === record[uidKey]);
    if (index !== -1) {
      const removed = fileListRef.value.splice(index, 1);
      emit('delete', removed[0][uidKey]);
    }
  }

  async function uploadApiByItem(item: FileItem) {
    try {
      if (!calibration.value.keyframes?.length) {
        createMessage.warning(
          '请先在时间轴上保存至少 1 个关键帧（拖动四角后点「保存当前关键帧」）',
        );
        return { success: false, error: new Error('no keyframes') };
      }
      if (selectedMatchId.value === undefined || selectedPeriod.value === undefined) {
        createMessage.warning('请先选择本视频对应的赛事和第一至第四节');
        return { success: false, error: new Error('missing match or period') };
      }
      item.status = UploadResultStatus.UPLOADING;
      const formData = new FormData();
      formData.append('video', item.file);
      formData.append('coordinates', JSON.stringify(calibration.value));
      formData.append('margin', String(Math.round(borderWidth.value)));
      formData.append('exclusion_zones', JSON.stringify(exclusionZones.value));
      formData.append('camera_mode', props.cameraMode);
      formData.append('match_id', String(selectedMatchId.value));
      formData.append('period', String(selectedPeriod.value));
      if (selectedCameraId.value) {
        formData.append('camera_id', selectedCameraId.value);
      }
      const ret = await fetch('/api/upload', {
        method: 'POST',
        body: formData,
      });
      const res = await ret.json();
      if (!ret.ok) {
        throw new Error(res.detail || '上传失败');
      }
      const { taskId } = res;
      emit('taskId', taskId);
      item.status = UploadResultStatus.SUCCESS;
      if (props.resultField) {
        // 适配预览组件而进行封装
        item.response = {
          code: 0,
          message: 'upload Success!',
        };
      }
      return {
        success: true,
        error: null,
      };
    } catch (e) {
      console.log(e);
      item.status = UploadResultStatus.ERROR;
      return {
        success: false,
        error: e,
      };
    }
  }

  // 点击开始上传
  async function handleStartUpload() {
    const { maxNumber } = props;
    if (fileListRef.value.length + props.previewFileList.length > maxNumber) {
      return createMessage.warning(t('component.upload.maxNumber', [maxNumber]));
    }
    try {
      isUploadingRef.value = true;
      // 只上传不是成功状态的
      const uploadFileList =
        fileListRef.value.filter((item) => item.status !== UploadResultStatus.SUCCESS) || [];
      const data = await Promise.all(
        uploadFileList.map((item) => {
          return uploadApiByItem(item);
        }),
      );
      isUploadingRef.value = false;
      // 生产环境:抛出错误
      const errorList = data.filter((item: any) => !item.success);
      if (errorList.length > 0) throw errorList;
    } catch (e) {
      isUploadingRef.value = false;
      throw e;
    }
  }

  //   点击保存
  function handleOk() {
    const { maxNumber } = props;

    if (fileListRef.value.length > maxNumber) {
      return createMessage.warning(t('component.upload.maxNumber', [maxNumber]));
    }
    if (isUploadingRef.value) {
      return createMessage.warning(t('component.upload.saveWarn'));
    }
    const fileList: string[] = [];

    // for (const item of fileListRef.value) {
    // const { status, response } = item;
    // if (status === UploadResultStatus.SUCCESS && response) {
    // fileList.push(response.url);
    // }
    // }
    // 存在一个上传成功的即可保存
    // if (fileList.length <= 0) {
    //   return createMessage.warning(t('component.upload.saveError'));
    // }
    fileListRef.value = [];
    closeModal();
    emit('change', fileList);
  }

  // 点击关闭：则所有操作不保存，包括上传的
  async function handleCloseFunc() {
    if (!isUploadingRef.value) {
      fileListRef.value = [];
      return true;
    } else {
      createMessage.warning(t('component.upload.uploadWait'));
      return false;
    }
  }
</script>
<style lang="less">
  .upload-modal {
    .ant-upload-list {
      display: none;
    }

    .ant-table-wrapper .ant-spin-nested-loading {
      padding: 0;
    }

    &-toolbar {
      display: flex;
      align-items: center;
      margin-bottom: 8px;

      &__btn {
        flex: 1;
        margin-left: 8px;
        text-align: right;
      }
    }

    .camera-profile-picker {
      display: grid;
      gap: 4px;
      margin: 12px 0 8px;

      label {
        color: rgb(0 0 0 / 85%);
      }
    }

    .field-hint {
      color: rgb(0 0 0 / 45%);
      font-size: 12px;
    }

    .calibration-quality {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 8px;
      font-size: 12px;
    }

    .quality-good {
      color: #389e0d;
    }

    .quality-warning {
      color: #d48806;
    }
  }
</style>
