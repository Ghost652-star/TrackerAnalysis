<template>
  <div class="match-stats-page">
    <a-card title="导入比赛技术统计">
      <p class="hint">
        支持 CSV、Excel 和比赛统计截图。图片会先由视觉模型转为草稿；请核对姓名与数值后再确认入库。
      </p>
      <input
        ref="nativeFileInput"
        class="native-file-input"
        type="file"
        accept=".csv,.xlsx,.xls,.png,.jpg,.jpeg,.webp"
        @change="handleNativeFileChange"
      />
      <a-button type="primary" :loading="previewing" @click="openNativeFilePicker">
        选择比赛数据文件
      </a-button>
      <a-alert v-if="errors.length" class="message" type="error" show-icon :message="errors.join('；')" />
      <a-alert v-if="warnings.length" class="message" type="warning" show-icon :message="warnings.join('；')" />
    </a-card>

    <a-card v-if="draft" title="校对后确认导入" class="editor-card">
      <a-form layout="vertical">
        <div class="match-grid">
          <a-form-item label="比赛日期"><a-input v-model:value="draft.match.matchDate" placeholder="YYYY-MM-DD" /></a-form-item>
          <a-form-item label="场地"><a-input v-model:value="draft.match.venue" /></a-form-item>
          <a-form-item label="球队 A"><a-input v-model:value="draft.match.teamAName" /></a-form-item>
          <a-form-item label="A 最终得分"><a-input-number v-model:value="draft.match.teamAScore" :min="0" /></a-form-item>
          <a-form-item label="球队 B"><a-input v-model:value="draft.match.teamBName" /></a-form-item>
          <a-form-item label="B 最终得分"><a-input-number v-model:value="draft.match.teamBScore" :min="0" /></a-form-item>
        </div>
      </a-form>
      <a-table :columns="columns" :data-source="draft.playerStats" :pagination="false" size="small" :scroll="{ x: 1450 }" row-key="rowKey">
        <template #bodyCell="{ column, record }">
          <a-input v-if="textFields.includes(String(column.dataIndex))" v-model:value="record[column.dataIndex]" />
          <a-input-number v-else-if="numberFields.includes(String(column.dataIndex))" v-model:value="record[column.dataIndex]" :min="0" />
        </template>
      </a-table>
      <div class="actions">
        <a-button type="primary" :loading="saving" @click="confirmImport">确认导入比赛数据</a-button>
      </div>
    </a-card>
  </div>
</template>

<script lang="ts" setup>
  import { ref } from 'vue';
  import { Alert as AAlert, Card as ACard, Form as AForm, FormItem as AFormItem, InputNumber as AInputNumber, Table as ATable } from 'ant-design-vue';
  import { useMessage } from '@/hooks/web/useMessage';

  interface Draft {
    match: Record<string, any>;
    playerStats: Record<string, any>[];
    warnings: string[];
  }

  const { createMessage } = useMessage();
  const draft = ref<Draft | null>(null);
  const previewing = ref(false);
  const saving = ref(false);
  const errors = ref<string[]>([]);
  const warnings = ref<string[]>([]);
  const nativeFileInput = ref<HTMLInputElement | null>(null);
  const textFields = ['teamName', 'jerseyNumber', 'playerName'];
  const numberFields = ['points', 'rebounds', 'assists', 'steals', 'blocks', 'twoPtMade', 'twoPtAttempted', 'threePtMade', 'threePtAttempted', 'freeThrowMade', 'freeThrowAttempted', 'defensiveRebounds', 'offensiveRebounds', 'turnovers'];
  const columns = [
    { title: '球队', dataIndex: 'teamName', width: 130 },
    { title: '号码', dataIndex: 'jerseyNumber', width: 80 },
    { title: '姓名', dataIndex: 'playerName', width: 140 },
    { title: '得分', dataIndex: 'points', width: 85 },
    { title: '篮板', dataIndex: 'rebounds', width: 85 },
    { title: '助攻', dataIndex: 'assists', width: 85 },
    { title: '抢断', dataIndex: 'steals', width: 85 },
    { title: '盖帽', dataIndex: 'blocks', width: 85 },
    { title: '两分命中', dataIndex: 'twoPtMade', width: 100 },
    { title: '两分出手', dataIndex: 'twoPtAttempted', width: 100 },
    { title: '三分命中', dataIndex: 'threePtMade', width: 100 },
    { title: '三分出手', dataIndex: 'threePtAttempted', width: 100 },
    { title: '罚球命中', dataIndex: 'freeThrowMade', width: 100 },
    { title: '罚球出手', dataIndex: 'freeThrowAttempted', width: 100 },
    { title: '失误', dataIndex: 'turnovers', width: 85 },
  ];

  function openNativeFilePicker() {
    nativeFileInput.value?.click();
  }

  async function handleNativeFileChange(event: Event) {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    // 清空 input，确保同一个文件修改后可以再次选择并触发 change。
    input.value = '';
    if (file) await previewImport(file);
  }

  async function previewImport(file: File) {
    previewing.value = true;
    errors.value = [];
    warnings.value = [];
    try {
      const data = new FormData();
      data.append('file', file);
      const response = await fetch('/api/matches/import-preview', { method: 'POST', body: data });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || '解析失败');
      const importedDraft = result.draft as Draft;
      importedDraft.playerStats.forEach((row, index) => (row.rowKey = `${index}-${row.teamName}-${row.jerseyNumber}`));
      draft.value = importedDraft;
      errors.value = result.errors || [];
      warnings.value = result.draft.warnings || [];
    } catch (error: any) {
      createMessage.error(error?.message || '比赛数据解析失败');
    } finally {
      previewing.value = false;
    }
    return false;
  }

  async function confirmImport() {
    if (!draft.value) return;
    saving.value = true;
    try {
      const response = await fetch('/api/matches', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(draft.value),
      });
      const result = await response.json();
      if (!response.ok) {
        errors.value = result.errors || [result.detail || '校验失败'];
        return;
      }
      createMessage.success(`比赛数据已入库：${result.match.teamAName} vs ${result.match.teamBName}`);
      warnings.value = result.warnings || [];
      draft.value = null;
    } catch {
      createMessage.error('保存比赛数据失败');
    } finally {
      saving.value = false;
    }
  }
</script>

<style lang="less" scoped>
  .match-stats-page { padding: 18px; }
  .editor-card { margin-top: 18px; }
  .hint { color: rgb(0 0 0 / 65%); }
  .message { margin-top: 14px; }
  .match-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0 16px; }
  .actions { margin-top: 18px; display: flex; justify-content: flex-end; }
  .native-file-input { display: none; }
</style>
