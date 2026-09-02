<template>
  <a-card v-if="match" class="match-stat-association" title="关联本场比赛技术统计">
    <p class="hint">
      已关联：{{ match.teamAName }} {{ match.teamAScore }} : {{ match.teamBScore }} {{ match.teamBName }}。
      为视频轨迹选择本场对应球员；不确定的轨迹可以暂不关联。
    </p>
    <a-table :data-source="rows" :columns="columns" :pagination="false" row-key="trackId" size="small">
      <template #bodyCell="{ column, record }">
        <a-select
          v-if="column.dataIndex === 'matchPlayerStatId'"
          v-model:value="record.matchPlayerStatId"
          allow-clear
          show-search
          option-filter-prop="label"
          placeholder="选择本场球员"
          :options="playerOptions"
          @change="save(record)"
        />
      </template>
    </a-table>
  </a-card>
</template>

<script lang="ts" setup>
  import { onMounted, ref } from 'vue';
  import { useMessage } from '@/hooks/web/useMessage';

  const props = defineProps<{ taskId: string }>();
  const { createMessage } = useMessage();
  const match = ref<any>(null);
  const rows = ref<any[]>([]);
  const playerOptions = ref<{ label: string; value: number }[]>([]);
  const columns = [
    { title: '轨迹 ID', dataIndex: 'trackId', width: 100 },
    { title: '视频队伍', dataIndex: 'role', width: 130 },
    { title: '已关联技术统计', dataIndex: 'matchPlayerStatId', minWidth: 260 },
  ];

  async function load() {
    const taskResponse = await fetch(`/api/task/${props.taskId}`);
    if (!taskResponse.ok) return;
    const task = await taskResponse.json();
    if (!task.matchId) return;
    const [playersResponse, associationResponse] = await Promise.all([
      fetch(`/api/matches/${task.matchId}/players`),
      fetch(`/api/task/${props.taskId}/association_table`),
    ]);
    if (!playersResponse.ok || !associationResponse.ok) return;
    const playersData = await playersResponse.json();
    const associationData = await associationResponse.json();
    match.value = playersData.match;
    rows.value = associationData.rows || [];
    playerOptions.value = (playersData.players || []).map((player: any) => ({
      value: player.id,
      label: `${player.teamName} · #${player.jerseyNumber || '-'} ${player.playerName || '未命名'} · ${player.points}分`,
    }));
  }

  async function save(row: any) {
    if (!row.matchPlayerStatId) return;
    const response = await fetch(`/api/task/${props.taskId}/track-match-player`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ trackId: row.trackId, matchPlayerStatId: row.matchPlayerStatId }),
    });
    if (!response.ok) {
      const result = await response.json();
      createMessage.error(result.detail || '关联失败');
      await load();
      return;
    }
    createMessage.success(`已关联轨迹 ${row.trackId}`);
  }

  onMounted(load);
</script>

<style lang="less" scoped>
  .match-stat-association { margin-top: 16px; width: 100%; }
  .hint { color: rgb(0 0 0 / 65%); margin-bottom: 12px; }
</style>
