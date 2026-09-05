<template>
  <div v-if="detail" class="match-detail">
    <a-card>
      <a-page-header :title="`${detail.match.teamAName} ${detail.match.teamAScore} : ${detail.match.teamBScore} ${detail.match.teamBName}`" :sub-title="[detail.match.matchDate, detail.match.venue].filter(Boolean).join(' · ')" @back="router.back()" />
    </a-card>
    <a-card class="mt-4" title="本场技术统计">
      <template #extra><a-button @click="showAdvanced = !showAdvanced">{{ showAdvanced ? '收起高级数据' : '更多数据' }}</a-button></template>
      <TeamTable v-for="team in teams" :key="team" :team="team" :players="playersByTeam(team)" :columns="columns" @open-video="openVideo" />
    </a-card>
    <a-card class="mt-4" title="视频分析任务">
      <a-empty v-if="!detail.videoTasks.length" description="本场尚未关联视频分析任务" />
      <a-list v-else :data-source="detail.videoTasks" size="small"><template #renderItem="{ item }"><a-list-item>{{ item.periodLabel }} · {{ item.contestName }} <a-tag class="ml-2">{{ item.status }}</a-tag></a-list-item></template></a-list>
    </a-card>
  </div>
  <a-spin v-else class="page-loading" />
</template>

<script lang="ts" setup>
  import { computed, defineComponent, h, onMounted, ref } from 'vue';
  import { Button as AButton, Card as ACard, Empty as AEmpty, List as AList, PageHeader as APageHeader, Spin as ASpin, Table as ATable } from 'ant-design-vue';
  import { useRoute, useRouter } from 'vue-router';
  import { fetchMatchCenterDetail } from '@/api/floorball/matchCenter';
  import { useMessage } from '@/hooks/web/useMessage';

  const route = useRoute();
  const router = useRouter();
  const { createMessage } = useMessage();
  const detail = ref<any>();
  const showAdvanced = ref(false);
  const teams = computed(() => detail.value ? [detail.value.match.teamAName, detail.value.match.teamBName] : []);
  const baseColumns = [
    { title: '球员', dataIndex: 'playerName', width: 145 }, { title: '号码', dataIndex: 'jerseyNumber', width: 70 },
    { title: '时间', dataIndex: 'minutes', width: 75 }, { title: '得分', dataIndex: 'points', width: 70 },
    { title: '篮板', dataIndex: 'rebounds', width: 70 }, { title: '助攻', dataIndex: 'assists', width: 70 },
    { title: '抢断', dataIndex: 'steals', width: 70 }, { title: '盖帽', dataIndex: 'blocks', width: 70 },
    { title: '两分', key: 'twoPt', width: 85 }, { title: '三分', key: 'threePt', width: 85 },
    { title: '罚球', key: 'freeThrow', width: 85 }, { title: '失误', dataIndex: 'turnovers', width: 70 },
  ];
  const columns = computed(() => showAdvanced.value ? [...baseColumns, { title: '正负值', dataIndex: 'plusMinus', width: 80 }, { title: '效率值', dataIndex: 'efficiency', width: 80 }, { title: '真实命中率', key: 'trueShootingPct', width: 100 }, { title: '视频分析', key: 'video', width: 150 }] : [...baseColumns, { title: '视频分析', key: 'video', width: 150 }]);
  const playersByTeam = (team: string) => detail.value.players.filter((player: any) => player.teamName === team);
  function openVideo(player: any) {
    if (player.videoStatus === 'available') router.push({ name: 'playerMatchCenterDetail', params: { playerId: player.playerId, matchId: detail.value.match.matchId } });
    else if (player.videoStatus === 'pending_association') createMessage.info('本场已有视频，请先在人工校正中将该球员对应到视频 Track ID。');
    else if (player.videoStatus === 'pending_results') createMessage.info('已关联视频轨迹，正在等待或重新生成运动分析结果。');
  }
  const TeamTable = defineComponent({
    props: { team: { type: String, required: true }, players: { type: Array, required: true }, columns: { type: Array, required: true } },
    emits: ['open-video'],
    setup(props, { emit }) {
      const status = (value: string) => ({ available: '查看视频分析', pending_association: '待关联', pending_results: '待生成' })[value] || '暂无视频';
      return () => h('section', { class: 'team-section' }, [
        h('h3', props.team),
        h(ATable, { columns: props.columns, dataSource: props.players, rowKey: 'id', pagination: false, size: 'small', scroll: { x: 1250 } }, {
          bodyCell: ({ column, record }: any) => {
            if (column.key === 'twoPt') return `${record.twoPtMade}/${record.twoPtAttempted}`;
            if (column.key === 'threePt') return `${record.threePtMade}/${record.threePtAttempted}`;
            if (column.key === 'freeThrow') return `${record.freeThrowMade}/${record.freeThrowAttempted}`;
            if (column.key === 'trueShootingPct') return record.trueShootingPct == null ? '—' : `${record.trueShootingPct}%`;
            if (column.key === 'video') return h(AButton, { type: record.videoStatus === 'available' ? 'link' : 'text', onClick: () => emit('open-video', record) }, () => status(record.videoStatus));
            return undefined;
          },
        }),
      ]);
    },
  });
  onMounted(async () => { try { detail.value = await fetchMatchCenterDetail(Number(route.params.matchId)); } catch { createMessage.error('获取赛事详情失败'); } });
</script>

<style scoped>
  .match-detail { padding: 18px; }
  .mt-4 { margin-top: 16px; }
  .team-section + .team-section { margin-top: 28px; }
  .team-section h3 { margin-bottom: 12px; }
  .page-loading { display: block; margin: 160px auto; }
</style>
