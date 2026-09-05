<template>
  <div v-if="detail" class="player-detail">
    <a-card><template #extra><a-button @click="openEditor">修正球员档案</a-button></template><a-page-header :title="detail.player.playerName" :sub-title="detail.player.teamName || '未设置球队'" @back="router.back()" /></a-card>
    <a-row class="mt-4" :gutter="16">
      <a-col v-for="item in summaryItems" :key="item.label" :xs="12" :md="6"><a-card><a-statistic :title="item.label" :value="item.value" /></a-card></a-col>
    </a-row>
    <a-card class="mt-4" title="参与比赛">
      <a-table :columns="columns" :data-source="detail.games" row-key="id" :pagination="false">
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'match'">{{ record.match.matchDate }} · {{ record.match.teamAName }} {{ record.match.teamAScore }} : {{ record.match.teamBScore }} {{ record.match.teamBName }}</template>
          <template v-else-if="column.key === 'video'"><a-tag :color="record.videoStatus === 'available' ? 'green' : 'default'">{{ videoText(record) }}</a-tag></template>
          <template v-else-if="column.key === 'action'"><a-button type="link" @click="openGame(record.matchId)">查看本场表现</a-button></template>
        </template>
      </a-table>
    </a-card>
    <a-modal v-model:open="editorOpen" title="修正球员档案" @ok="saveProfile">
      <a-form layout="vertical"><a-form-item label="球员姓名"><a-input v-model:value="editedName" /></a-form-item><a-form-item label="所属球队"><a-input v-model:value="editedTeam" /></a-form-item><a-form-item><a-checkbox v-model:checked="confirmed">已确认该球员姓名和球队无误</a-checkbox></a-form-item></a-form>
      <p class="text-gray-500">确认会清除“待核对”标记，但不会改写任何一场比赛的原始技术统计。</p>
    </a-modal>
  </div>
  <a-spin v-else class="page-loading" />
</template>

<script lang="ts" setup>
  import { computed, onMounted, ref } from 'vue';
  import { Card as ACard, Checkbox as ACheckbox, Col as ACol, Form as AForm, FormItem as AFormItem, Modal as AModal, PageHeader as APageHeader, Row as ARow, Statistic as AStatistic, Table as ATable, Tag as ATag, Spin as ASpin } from 'ant-design-vue';
  import { useRoute, useRouter } from 'vue-router';
  import { fetchPlayerCenterDetail, updatePlayerProfile } from '@/api/floorball/matchCenter';
  import { useMessage } from '@/hooks/web/useMessage';

  const route = useRoute(); const router = useRouter(); const { createMessage } = useMessage(); const detail = ref<any>(); const editorOpen = ref(false); const editedName = ref(''); const editedTeam = ref(''); const confirmed = ref(true);
  const columns = [{ title: '比赛', key: 'match', minWidth: 340 }, { title: '得分', dataIndex: 'points', width: 80 }, { title: '篮板', dataIndex: 'rebounds', width: 80 }, { title: '助攻', dataIndex: 'assists', width: 80 }, { title: '视频状态', key: 'video', width: 120 }, { title: '操作', key: 'action', width: 130 }];
  const summaryItems = computed(() => detail.value ? [{ label: '参加比赛', value: detail.value.summary.matchCount }, { label: '累计得分', value: detail.value.summary.totalPoints }, { label: '累计篮板', value: detail.value.summary.totalRebounds }, { label: '累计助攻', value: detail.value.summary.totalAssists }] : []);
  const videoText = (record: any) => {
    if (record.videoStatus === 'available') {
      const labels = (record.videoPeriods || []).map((item: any) => item.periodLabel).filter(Boolean);
      return labels.length ? `可查看：${labels.join('、')}` : '可查看';
    }
    return ({ pending_association: '待关联', pending_results: '待生成' })[record.videoStatus] || '暂无视频';
  };
  const openGame = (matchId: number) => router.push({ name: 'playerMatchCenterDetail', params: { playerId: route.params.playerId, matchId } });
  const openEditor = () => { editedName.value = detail.value.player.playerName; editedTeam.value = detail.value.player.teamName; confirmed.value = true; editorOpen.value = true; };
  async function saveProfile() { try { await updatePlayerProfile(Number(route.params.playerId), { playerName: editedName.value, teamName: editedTeam.value, confirmed: confirmed.value }); detail.value = await fetchPlayerCenterDetail(Number(route.params.playerId)); editorOpen.value = false; createMessage.success('球员档案已更新'); } catch { createMessage.error('保存球员档案失败'); } }
  onMounted(async () => { try { detail.value = await fetchPlayerCenterDetail(Number(route.params.playerId)); } catch { createMessage.error('获取球员详情失败'); } });
</script>

<style scoped>.player-detail{padding:18px}.mt-4{margin-top:16px}.page-loading{display:block;margin:160px auto}</style>
