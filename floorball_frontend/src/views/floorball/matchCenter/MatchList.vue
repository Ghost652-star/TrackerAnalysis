<template>
  <a-card title="赛事管理">
    <template #extra><a-button type="primary" @click="goImport">导入比赛技术统计</a-button></template>
    <a-alert class="mb-4" type="info" show-icon message="每一行代表一场比赛；比赛数据与视频分析会在同一赛事详情中汇总。" />
    <a-table :columns="columns" :data-source="matches" row-key="matchId" :loading="loading" :pagination="false">
      <template #bodyCell="{ column, record }">
        <template v-if="column.key === 'score'">{{ record.teamAName }} {{ record.teamAScore }} : {{ record.teamBScore }} {{ record.teamBName }}</template>
        <template v-else-if="column.key === 'videoStatus'"><a-tag :color="videoTag(record.videoStatus)">{{ videoLabel(record.videoStatus) }}</a-tag></template>
        <template v-else-if="column.key === 'action'">
          <a-button type="link" @click="openMatch(record.matchId)">查看赛事</a-button>
          <a-button danger type="link" @click="confirmDelete(record)">删除赛事</a-button>
        </template>
      </template>
    </a-table>
  </a-card>
</template>

<script lang="ts" setup>
  import { onMounted, ref } from 'vue';
  import { Alert as AAlert, Button as AButton, Card as ACard, Modal, Table as ATable, Tag as ATag } from 'ant-design-vue';
  import { useRouter } from 'vue-router';
  import { deleteMatchCenter, fetchMatchCenterList, type MatchSummary } from '@/api/floorball/matchCenter';
  import { useMessage } from '@/hooks/web/useMessage';

  const router = useRouter();
  const { createMessage } = useMessage();
  const loading = ref(false);
  const matches = ref<MatchSummary[]>([]);
  const columns = [
    { title: '比赛日期', dataIndex: 'matchDate', width: 130 },
    { title: '比赛信息', key: 'score', minWidth: 340 },
    { title: '场地', dataIndex: 'venue', minWidth: 180 },
    { title: '技术统计', dataIndex: 'statsImported', width: 110, customRender: () => '已导入' },
    { title: '视频分析', key: 'videoStatus', width: 120 },
    { title: '操作', key: 'action', width: 180 },
  ];
  const videoLabel = (status: string) => ({ completed: '已完成', processing: '处理中', none: '暂无视频' })[status] || '处理中';
  const videoTag = (status: string) => ({ completed: 'green', processing: 'blue', none: 'default' })[status] || 'blue';
  const openMatch = (matchId: number) => router.push({ name: 'matchCenterDetail', params: { matchId } });
  const goImport = () => router.push({ name: 'matchStatsImport' });
  function confirmDelete(record: MatchSummary) {
    Modal.confirm({
      title: '删除赛事？',
      content: `将删除“${record.teamAName} ${record.teamAScore} : ${record.teamBScore} ${record.teamBName}”的数据库统计与视频任务关联。原始视频和报告文件会保留。`,
      okText: '确认删除',
      okType: 'danger',
      cancelText: '取消',
      async onOk() {
        try {
          await deleteMatchCenter(record.matchId);
          createMessage.success('赛事已删除，原始文件未删除');
          await load();
        } catch {
          createMessage.error('删除赛事失败');
        }
      },
    });
  }
  async function load() {
    loading.value = true;
    try { matches.value = (await fetchMatchCenterList()).matches; }
    catch { createMessage.error('获取赛事列表失败'); }
    finally { loading.value = false; }
  }
  onMounted(load);
</script>
