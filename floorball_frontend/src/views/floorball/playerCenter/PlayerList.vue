<template>
  <a-card title="球员管理">
    <a-alert class="mb-4" type="info" show-icon message="球员由导入的比赛技术统计自动建立；“待核对”表示导入时姓名可能不完整，修正并确认后即可清除。" />
    <div class="filter-bar">
      <a-select v-model:value="selectedTeam" allow-clear placeholder="按球队筛选" class="team-filter">
        <a-select-option v-for="team in teams" :key="team" :value="team">{{ team }}</a-select-option>
      </a-select>
      <a-input-search v-model:value="keyword" allow-clear placeholder="按球员姓名搜索" class="name-filter" />
      <span class="result-count">当前显示 {{ filteredPlayers.length }} / {{ players.length }} 名球员</span>
    </div>
    <a-table :columns="columns" :data-source="filteredPlayers" row-key="playerId" :loading="loading" :pagination="pagination">
      <template #bodyCell="{ column, record }">
        <template v-if="column.key === 'review'"><a-tooltip v-if="record.nameNeedsReview" title="导入时姓名可能不完整或识别有误，请人工确认"><a-tag color="orange">待核对</a-tag></a-tooltip><a-tag v-else color="green">已核对</a-tag></template>
        <template v-else-if="column.key === 'action'"><a-button type="link" @click="openPlayer(record.playerId)">查看球员</a-button><a-button type="link" @click="openEditor(record)">修正信息</a-button></template>
      </template>
    </a-table>
    <a-modal v-model:open="editorOpen" title="修正球员信息" @ok="saveProfile">
      <a-form layout="vertical">
        <a-form-item label="球员姓名"><a-input v-model:value="editedName" placeholder="请输入完整姓名" /></a-form-item>
        <a-form-item label="所属球队"><a-input v-model:value="editedTeam" placeholder="请输入球队名称" /></a-form-item>
        <a-form-item><a-checkbox v-model:checked="confirmed">已确认该球员姓名和球队无误</a-checkbox></a-form-item>
      </a-form>
      <p class="editor-hint">确认只会清除“待核对”标记，不会修改历史比赛的得分、篮板等统计数值。</p>
    </a-modal>
  </a-card>
</template>

<script lang="ts" setup>
  import { computed, onMounted, ref } from 'vue';
  import { Alert as AAlert, Card as ACard, Checkbox as ACheckbox, Form as AForm, FormItem as AFormItem, Input as AInput, InputSearch as AInputSearch, Modal as AModal, Select as ASelect, SelectOption as ASelectOption, Table as ATable, Tag as ATag, Tooltip as ATooltip } from 'ant-design-vue';
  import { useRouter } from 'vue-router';
  import { fetchPlayerCenterList, updatePlayerProfile } from '@/api/floorball/matchCenter';
  import { useMessage } from '@/hooks/web/useMessage';

  const router = useRouter();
  const { createMessage } = useMessage();
  const loading = ref(false);
  const players = ref<any[]>([]);
  const selectedTeam = ref<string | undefined>();
  const keyword = ref('');
  const editorOpen = ref(false);
  const editingPlayerId = ref<number>();
  const editedName = ref('');
  const editedTeam = ref('');
  const confirmed = ref(true);
  const teams = computed(() => [...new Set(players.value.map((player) => player.teamName).filter(Boolean))].sort());
  const filteredPlayers = computed(() => {
    const query = keyword.value.trim().toLocaleLowerCase();
    return players.value.filter((player) => {
      const teamMatches = !selectedTeam.value || player.teamName === selectedTeam.value;
      const nameMatches = !query || String(player.playerName || '').toLocaleLowerCase().includes(query);
      return teamMatches && nameMatches;
    });
  });
  const pagination = { pageSize: 20, showSizeChanger: true, showTotal: (total: number) => `共 ${total} 名` };
  const columns = [
    { title: '球员', dataIndex: 'playerName', width: 160 }, { title: '球队', dataIndex: 'teamName', width: 180 },
    { title: '参赛场数', dataIndex: 'matchCount', width: 110 }, { title: '累计得分', dataIndex: 'totalPoints', width: 110 },
    { title: '场均得分', dataIndex: 'averagePoints', width: 110 }, { title: '最近比赛', dataIndex: 'latestMatchDate', width: 130 },
    { title: '核对状态', key: 'review', width: 110 }, { title: '操作', key: 'action', width: 190 },
  ];
  const openPlayer = (playerId: number) => router.push({ name: 'playerCenterDetail', params: { playerId } });
  function openEditor(player: any) {
    editingPlayerId.value = player.playerId;
    editedName.value = player.playerName || '';
    editedTeam.value = player.teamName || '';
    confirmed.value = true;
    editorOpen.value = true;
  }
  async function saveProfile() {
    if (!editingPlayerId.value || !editedName.value.trim()) {
      createMessage.warning('球员姓名不能为空');
      return;
    }
    try {
      await updatePlayerProfile(editingPlayerId.value, { playerName: editedName.value, teamName: editedTeam.value, confirmed: confirmed.value });
      editorOpen.value = false;
      await load();
      createMessage.success('球员信息已更新');
    } catch { createMessage.error('保存球员信息失败'); }
  }
  async function load() {
    loading.value = true;
    try { players.value = (await fetchPlayerCenterList()).players; }
    catch { createMessage.error('获取球员列表失败'); }
    finally { loading.value = false; }
  }
  onMounted(load);
</script>

<style scoped>
  .mb-4 { margin-bottom: 16px; }
  .filter-bar { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
  .team-filter { width: 240px; }
  .name-filter { width: 280px; }
  .result-count { margin-left: auto; color: rgb(0 0 0 / 45%); }
  .editor-hint { color: rgb(0 0 0 / 45%); }
  @media (max-width: 768px) { .filter-bar { align-items: stretch; flex-direction: column; } .team-filter, .name-filter { width: 100%; } .result-count { margin-left: 0; } }
</style>
