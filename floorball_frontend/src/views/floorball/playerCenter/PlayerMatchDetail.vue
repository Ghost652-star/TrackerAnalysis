<template>
  <div v-if="detail" class="player-match-detail">
    <a-card><a-page-header :title="`${detail.player.playerName} · 本场表现`" :sub-title="matchLabel" @back="router.back()" /></a-card>
    <a-card class="mt-4" title="官方技术统计（导入数据）"><a-descriptions bordered :column="{ xs: 2, md: 4 }"><a-descriptions-item v-for="item in statItems" :key="item.label" :label="item.label">{{ item.value }}</a-descriptions-item></a-descriptions></a-card>
    <a-card v-if="periodLinks.length" class="mt-4" title="视频运动分析（按节次）">
      <a-alert class="mb-4" type="info" show-icon message="下方热图、轨迹、雷达图只对应当前选中节次；上方官方技术统计始终是整场比赛数据。" />
      <a-select v-model:value="selectedTaskId" class="task-select"><a-select-option v-for="link in periodLinks" :key="link.task.taskId" :value="link.task.taskId">{{ link.periodLabel }} · {{ link.task.contestName }}</a-select-option></a-select>
      <a-row :gutter="16" class="mt-4"><a-col :xs="24" :md="12"><a-card :title="`${selectedLink.periodLabel}活动热图`" size="small"><img v-if="result?.heatMapPath" class="analysis-image" :src="resultUrl(result.heatMapPath)" alt="活动热图" /><a-empty v-else description="该节暂无热图" /></a-card></a-col><a-col :xs="24" :md="12"><a-card :title="`${selectedLink.periodLabel}跑位轨迹`" size="small"><img v-if="result?.trackPath" class="analysis-image" :src="resultUrl(result.trackPath)" alt="跑位轨迹" /><a-empty v-else description="该节暂无轨迹" /></a-card></a-col></a-row>
      <a-row :gutter="16" class="mt-4"><a-col :xs="12" :md="6" v-for="item in movementItems" :key="item.label"><a-statistic :title="item.label" :value="item.value" :suffix="item.suffix" /></a-col></a-row>
      <a-card class="mt-4" :title="`${selectedLink.periodLabel}综合能力雷达`"><SegmentRadarChart :result="result" :title="`${selectedLink.periodLabel}视频指标`" /></a-card>
    </a-card>
    <a-alert v-else class="mt-4" type="info" show-icon message="本场尚未完成该球员任一节视频的 Track ID 关联，因此仅展示官方整场技术统计。" />
  </div>
  <a-spin v-else class="page-loading" />
</template>

<script lang="ts" setup>
  import { computed, onMounted, ref } from 'vue';
  import { Alert as AAlert, Card as ACard, Col as ACol, Descriptions as ADescriptions, DescriptionsItem as ADescriptionsItem, Empty as AEmpty, PageHeader as APageHeader, Row as ARow, Select as ASelect, SelectOption as ASelectOption, Spin as ASpin, Statistic as AStatistic } from 'ant-design-vue';
  import { useRoute, useRouter } from 'vue-router';
  import { fetchPlayerMatchCenterDetail } from '@/api/floorball/matchCenter';
  import { getResultUrlPath } from '@/utils/resultUrl';
  import { useMessage } from '@/hooks/web/useMessage';
  import SegmentRadarChart from './SegmentRadarChart.vue';

  const route = useRoute(); const router = useRouter(); const { createMessage } = useMessage(); const detail = ref<any>(); const selectedTaskId = ref('');
  const periodLinks = computed(() => detail.value?.game?.videoPeriods || []);
  const selectedLink = computed(() => periodLinks.value.find((link: any) => link.task.taskId === selectedTaskId.value) || periodLinks.value[0] || { task: {}, result: {}, periodLabel: '' });
  const result = computed(() => selectedLink.value?.result);
  const matchLabel = computed(() => { const match = detail.value?.game?.match; return match ? `${match.matchDate} · ${match.teamAName} ${match.teamAScore} : ${match.teamBScore} ${match.teamBName}` : ''; });
  const statItems = computed(() => { const game = detail.value?.game; return game ? [{ label: '上场时间', value: game.minutes ?? '—' }, { label: '得分', value: game.points }, { label: '篮板', value: game.rebounds }, { label: '助攻', value: game.assists }, { label: '抢断', value: game.steals }, { label: '盖帽', value: game.blocks }, { label: '两分', value: `${game.twoPtMade}/${game.twoPtAttempted}` }, { label: '三分', value: `${game.threePtMade}/${game.threePtAttempted}` }, { label: '罚球', value: `${game.freeThrowMade}/${game.freeThrowAttempted}` }, { label: '失误', value: game.turnovers }] : []; });
  const movementItems = computed(() => result.value ? [{ label: '跑动距离', value: result.value.totalMovement || 0, suffix: '米' }, { label: '转向次数', value: result.value.changeDirectionTimes || 0, suffix: '次' }, { label: '高强度时间', value: result.value.highIntensityRunningTime || 0, suffix: '秒' }, { label: '视频 Track ID', value: selectedLink.value?.trackId || '—', suffix: '' }] : []);
  const resultUrl = (path: string) => getResultUrlPath(path);
  onMounted(async () => { try { detail.value = await fetchPlayerMatchCenterDetail(Number(route.params.playerId), Number(route.params.matchId)); selectedTaskId.value = periodLinks.value[0]?.task.taskId || ''; } catch { createMessage.error('获取球员单场表现失败'); } });
</script>

<style scoped>.player-match-detail{padding:18px}.mt-4{margin-top:16px}.mb-4{margin-bottom:16px}.task-select{width:420px;max-width:100%}.analysis-image{display:block;width:100%;max-height:420px;object-fit:contain}.page-loading{display:block;margin:160px auto}</style>
