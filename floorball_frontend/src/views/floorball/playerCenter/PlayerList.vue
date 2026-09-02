<template>
  <a-card title="球员管理">
    <a-alert class="mb-4" type="info" show-icon message="球员由导入的比赛技术统计自动建立；同名同队的多场数据会汇总到同一名球员。" />
    <a-table :columns="columns" :data-source="players" row-key="playerId" :loading="loading" :pagination="false">
      <template #bodyCell="{ column, record }">
        <template v-if="column.key === 'review'"><a-tag v-if="record.nameNeedsReview" color="orange">待核对</a-tag><span v-else>—</span></template>
        <template v-else-if="column.key === 'action'"><a-button type="link" @click="openPlayer(record.playerId)">查看球员</a-button></template>
      </template>
    </a-table>
  </a-card>
</template>

<script lang="ts" setup>
  import { onMounted, ref } from 'vue';
  import { Alert as AAlert, Card as ACard, Table as ATable, Tag as ATag } from 'ant-design-vue';
  import { useRouter } from 'vue-router';
  import { fetchPlayerCenterList } from '@/api/floorball/matchCenter';
  import { useMessage } from '@/hooks/web/useMessage';

  const router = useRouter();
  const { createMessage } = useMessage();
  const loading = ref(false);
  const players = ref<any[]>([]);
  const columns = [
    { title: '球员', dataIndex: 'playerName', width: 160 }, { title: '球队', dataIndex: 'teamName', width: 180 },
    { title: '参赛场数', dataIndex: 'matchCount', width: 110 }, { title: '累计得分', dataIndex: 'totalPoints', width: 110 },
    { title: '场均得分', dataIndex: 'averagePoints', width: 110 }, { title: '最近比赛', dataIndex: 'latestMatchDate', width: 130 },
    { title: '核对状态', key: 'review', width: 110 }, { title: '操作', key: 'action', width: 120 },
  ];
  const openPlayer = (playerId: number) => router.push({ name: 'playerCenterDetail', params: { playerId } });
  onMounted(async () => {
    loading.value = true;
    try { players.value = (await fetchPlayerCenterList()).players; }
    catch { createMessage.error('获取球员列表失败'); }
    finally { loading.value = false; }
  });
</script>
