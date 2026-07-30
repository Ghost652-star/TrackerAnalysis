<template>
  <div>
    <BasicTable @register="registerTable" @edit-change="handleEditChange" :showSelectionBar="false">
      <template #bodyCell="{ column, record }">
        <template v-if="column.key === 'action'">
          <TableAction :actions="getTableActions(record)" />
        </template>
      </template>
      <template #toolbar>
        <a-button type="warning" @click="handleDeleteTasks">删除选中数据</a-button>
      </template>
    </BasicTable>
  </div>
</template>

<script lang="ts" setup>
  /**
   * taskTable：视频分析任务管理表格
   * 展示所有历史任务的状态、进度和时间，支持删除
   */
  import { ref, computed, onMounted, defineProps, h } from 'vue';
  import { cloneDeep } from 'lodash-es';
  import {
    BasicTable,
    useTable,
    TableAction,
    BasicColumn,
    ActionItem,
    EditRecordRow,
    FormProps,
  } from '@/components/Table';
  import { useMessage } from '@/hooks/web/useMessage';
  import { message as antdMessage } from 'ant-design-vue';

  // 类型声明
  type TaskRecord = EditRecordRow & {
    taskId: string;
    contestName: string;
    taskTime: string;
    status: string;
  };

  // 属性定义
  const props = defineProps<{
    columns?: BasicColumn[];
  }>();

  // 依赖注入
  const { createMessage } = useMessage();

  // 表格状态
  const tasksData = ref<TaskRecord[]>([]);
  const currentEditingKey = ref<string>('');

  // 列配置
  const getTableColumns = computed(() => props.columns || createDefaultColumns());

  // 生命周期
  onMounted(initializeTableData);

  // 暴露方法
  defineExpose({ getSelectedTaskId });

  /* ---------- 工具函数 ---------- */
  function createDefaultColumns(): BasicColumn[] {
    return [
      {
        title: '上传时间',
        dataIndex: 'taskTime',
        width: 200,
        editRow: false,
        sorter: (a: TaskRecord, b: TaskRecord) =>
          new Date(a.taskTime).getTime() - new Date(b.taskTime).getTime(),
        defaultSortOrder: 'descend',
      },
      { title: '比赛名称', dataIndex: 'contestName', width: 200, editRow: true, sorter: true },
    ];
  }

  function createTableConfig() {
    return {
      title: '任务管理',
      titleHelpMessage: ['任务管理'],
      columns: getTableColumns.value,
      showIndexColumn: false,
      showTableSetting: true,
      tableSetting: { fullScreen: true },
      actionColumn: { width: 150, title: '操作', dataIndex: 'action' },
      rowSelection: { type: 'checkbox' },
      useSearchForm: true,
      formConfig: createSearchFormConfig(),
    };
  }

  const [
    registerTable,
    { reload: reloadTable, setTableData, getSelectRows, setLoading, clearSelectedRowKeys },
  ] = useTable(createTableConfig());

  /* ---------- 数据操作 ---------- */
  async function initializeTableData() {
    await reloadTaskData();
  }

  async function reloadTaskData() {
    setLoading(true);
    try {
      const response = await fetch('/api/tasks');
      const remoteData = await response.json();
      setTableData(formatTaskData(remoteData));
    } finally {
      setLoading(false);
    }
  }

  function formatTaskData(rawData: any[]): TaskRecord[] {
    return rawData
      .filter((task) => task.status === 'completed')
      .map((task) => ({
        taskId: task.taskId,
        contestName: task.contestName,
        taskTime: task.taskTime,
        status: task.status,
      }));
  }

  /* ---------- 事件处理 ---------- */
  async function handleDeleteTasks() {
    const selectedTasks = getSelectRows();
    if (!selectedTasks.length) {
      antdMessage.info('请先选择要删除的行');
      return;
    }

    const results = await Promise.allSettled(selectedTasks.map(deleteTask));
    const failedTasks = results
      .map((result, index) => ({ result, task: selectedTasks[index] }))
      .filter(({ result }) => result.status === 'rejected')
      .map(({ task }) => task.contestName);

    clearSelectedRowKeys();
    await reloadTaskData();

    const successCount = selectedTasks.length - failedTasks.length;
    if (successCount > 0) {
      antdMessage.success(`成功删除 ${successCount} 条数据`);
    }
    if (failedTasks.length > 0) {
      createMessage.error(`删除失败: ${failedTasks.join(', ')}`);
    }
  }

  async function deleteTask(task: TaskRecord) {
    const response = await fetch(`/api/task/${task.taskId}`, { method: 'DELETE' });
    if (!response.ok) {
      let detail = '删除失败';
      try {
        const data = await response.json();
        detail = data.detail || detail;
      } catch {
        // ignore parse errors
      }
      throw new Error(detail);
    }
  }

  /* ---------- 表格行操作 ---------- */
  function getTableActions(record: TaskRecord): ActionItem[] {
    return record.editable
      ? [
          { label: '保存', onClick: () => handleSaveTask(record) },
          { label: '取消', onClick: () => record.onEdit?.(false) },
        ]
      : [
          {
            label: '编辑',
            disabled: !!currentEditingKey.value && currentEditingKey.value !== record.key,
            onClick: () => startEditing(record),
          },
          {
            label: '下载分析报告',
            onClick: () => handleDownload(record),
          },
        ];
  }

  function startEditing(record: TaskRecord) {
    currentEditingKey.value = record.key;
    if (!record.originalData) {
      record.originalData = cloneDeep(record);
    }
    record.onEdit?.(true);
  }

  async function handleSaveTask(record: TaskRecord) {
    const isValid = await record.onValid?.();
    if (!isValid) {
      antdMessage.error('请填写正确的数据');
      return;
    }

    try {
      const changes = getChangedFields(record);
      if (Object.keys(changes).length === 0) {
        antdMessage.info('未检测到数据变更');
        return;
      }

      await submitTaskChanges(record.taskId, changes);
      record.onEdit?.(false, true);
      currentEditingKey.value = '';
      antdMessage.success('保存成功');
    } catch (error) {
      antdMessage.error('保存失败');
    }
  }

  async function handleDownload(record: TaskRecord) {
    try {
      console.log('Download:', record.taskId);
      const response = await fetch(`/api/download/pdf/${record.taskId}`);
      if (!response.ok) throw new Error('下载失败');

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${record.taskId}_files.zip`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
    } catch (error) {
      createMessage.error('文件下载失败');
    }
  }

  function getChangedFields(record: TaskRecord): Record<string, any> {
    const changes: Record<string, any> = {};
    for (const key in record.editValueRefs) {
      if (record.editValueRefs[key] !== record.originalData[key] && key !== 'taskId') {
        changes[key] = record.editValueRefs[key];
      }
    }
    return changes;
  }

  async function submitTaskChanges(taskId: string, changes: Record<string, any>) {
    const formData = new FormData();
    Object.entries(changes).forEach(([key, value]) => {
      formData.append(key, value);
    });

    await fetch(`/api/task/${taskId}`, {
      method: 'PUT',
      body: formData,
    });
  }

  /* ---------- 辅助函数 ---------- */
  function createSearchFormConfig(): Partial<FormProps> {
    return {
      labelWidth: 100,
      schemas: [
        {
          field: 'taskTime',
          label: '上传时间',
          component: 'Input',
          colProps: { xl: 12, xxl: 8 },
        },
        {
          field: 'contestName',
          label: '比赛名称',
          component: 'Input',
          colProps: { xl: 12, xxl: 8 },
        },
      ],
    };
  }

  function getSelectedTaskId(): number {
    const selected = getSelectRows();
    if (selected.length === 0) return 0;
    if (selected.length > 1) return -1;
    return selected[0].taskId;
  }

  function handleEditChange({ column, value, record }) {
    console.log('Edit changed:', column, value, record);
  }

  onMounted(() => {
    console.log('TaskTable mounted');
  });
</script>

<style lang="less" scoped>
.basic-table :deep(td) {
  padding-top: 14px !important;
  padding-bottom: 14px !important;
}
</style>
