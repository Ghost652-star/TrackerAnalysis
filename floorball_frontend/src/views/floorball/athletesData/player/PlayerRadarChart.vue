<template>
  <div ref="chartRef" :style="{ height: '400px', width: '100%' }"></div>
</template>

<script lang="ts" setup>
  import { ref, onMounted, watchEffect, computed } from 'vue';
  import { useECharts } from '@/hooks/web/useECharts';
  import type { Ref } from 'vue';
  import {
    ACCELERATION_UNIT,
    SPEED_UNIT,
    enrichPlayerResult,
    maxOfList,
  } from '@/views/floorball/athletesData/utils/playerMetrics';

  interface PlayerRadarData {
    playerId: string;
    playerName: string;
    totalDistance: number;
    directionChanges: number;
    highIntensityTime: number;
    maxSpeed: number;
    maxAcceleration: number;
  }

  const props = defineProps<{
    playerId: number | string;
  }>();

  const chartRef = ref<HTMLDivElement | null>(null);
  const { setOptions } = useECharts(chartRef as Ref<HTMLDivElement>);
  const loading = ref(true);
  const allPlayersData = ref<PlayerRadarData[]>([]);

  const currentPlayerId = computed(() => String(props.playerId));

  const getPlayerStats = async (playerId: string): Promise<PlayerRadarData> => {
    try {
      const [infoRes, resultsRes] = await Promise.all([
        fetch(`/api/playerdata/${playerId}`),
        fetch(`/api/player/${playerId}/results`),
      ]);

      const info = await infoRes.json();
      const results = await resultsRes.json();
      const enriched = Array.isArray(results) ? results.map(enrichPlayerResult) : [];

      return {
        playerId,
        playerName: info.playerName,
        totalDistance: enriched.reduce((sum, r) => sum + (r.total_movement || 0), 0),
        directionChanges: enriched.reduce((sum, r) => sum + (r.change_direction_times || 0), 0),
        highIntensityTime: enriched.reduce(
          (sum, r) => sum + (r.high_intensity_running_time || 0),
          0,
        ),
        maxSpeed: maxOfList(enriched.flatMap((r) => r.parsedSpeedList)),
        maxAcceleration: maxOfList(enriched.flatMap((r) => r.parsedAccelerationList)),
      };
    } catch (e) {
      console.error(`获取运动员${playerId}数据失败:`, e);
      return {
        playerId,
        playerName: '未知运动员',
        totalDistance: 0,
        directionChanges: 0,
        highIntensityTime: 0,
        maxSpeed: 0,
        maxAcceleration: 0,
      };
    }
  };

  const fetchAllPlayersData = async () => {
    try {
      loading.value = true;
      const playersRes = await fetch('/api/playerdata');
      const players = await playersRes.json();
      const data = await Promise.all(players.map((p: { playerId: number }) => getPlayerStats(String(p.playerId))));
      allPlayersData.value = data.filter((d) => d !== null);
    } catch (e) {
      console.error('获取运动员数据失败:', e);
      allPlayersData.value = [];
    } finally {
      loading.value = false;
    }
  };

  const safeRatio = (value: number, max: number) => {
    if (!max || max <= 0) return 0;
    return value / max;
  };

  const generateRadarOptions = computed(() => {
    if (allPlayersData.value.length === 0) return null;

    const maxValues = {
      totalDistance: Math.max(...allPlayersData.value.map((d) => d.totalDistance), 0),
      directionChanges: Math.max(...allPlayersData.value.map((d) => d.directionChanges), 0),
      highIntensityTime: Math.max(...allPlayersData.value.map((d) => d.highIntensityTime), 0),
      maxSpeed: Math.max(...allPlayersData.value.map((d) => d.maxSpeed), 0),
      maxAcceleration: Math.max(...allPlayersData.value.map((d) => d.maxAcceleration), 0),
    };

    const radarData = allPlayersData.value.map((player) => ({
      name: player.playerName,
      raw: player,
      value: [
        safeRatio(player.totalDistance, maxValues.totalDistance),
        safeRatio(player.directionChanges, maxValues.directionChanges),
        safeRatio(player.highIntensityTime, maxValues.highIntensityTime),
        safeRatio(player.maxSpeed, maxValues.maxSpeed),
        safeRatio(player.maxAcceleration, maxValues.maxAcceleration),
      ],
      itemStyle: {
        color: player.playerId === currentPlayerId.value ? '#b6a2de' : '#5ab1ef',
      },
      areaStyle: {
        color:
          player.playerId === currentPlayerId.value
            ? 'rgba(182, 162, 222, 0.4)'
            : 'rgba(90, 177, 239, 0.4)',
      },
    }));

    return {
      legend: {
        bottom: 20,
        data: allPlayersData.value.map((d) => d.playerName),
      },
      tooltip: {
        trigger: 'item',
        formatter: (params: { data: { name: string; raw: PlayerRadarData } }) => {
          const raw = params.data.raw;
          return `
          ${params.data.name}<br/>
          总跑动：${raw.totalDistance.toFixed(2)} 米<br/>
          转向次数：${raw.directionChanges} 次<br/>
          高强度时间：${raw.highIntensityTime.toFixed(2)} 秒<br/>
          最大速度：${raw.maxSpeed.toFixed(2)} ${SPEED_UNIT}<br/>
          最大加速度：${raw.maxAcceleration.toFixed(2)} ${ACCELERATION_UNIT}
        `;
        },
      },
      radar: {
        center: ['50%', '45%'],
        radius: '65%',
        splitNumber: 4,
        indicator: [
          { name: '总跑动距离', max: maxValues.totalDistance || 1 },
          { name: '转向次数', max: maxValues.directionChanges || 1 },
          { name: '高强度时间', max: maxValues.highIntensityTime || 1 },
          { name: '最大速度', max: maxValues.maxSpeed || 1 },
          { name: '最大加速度', max: maxValues.maxAcceleration || 1 },
        ],
        splitArea: {
          areaStyle: {
            color: [
              'rgba(25,100,250,0.1)',
              'rgba(25,100,250,0.2)',
              'rgba(25,100,250,0.4)',
              'rgba(25,100,250,0.6)',
            ],
          },
        },
      },
      series: [
        {
          type: 'radar',
          areaStyle: {
            shadowBlur: 0,
            shadowColor: 'rgba(0,0,0,.2)',
            shadowOffsetX: 0,
            shadowOffsetY: 10,
            opacity: 1,
          },
          data: radarData,
        },
      ],
    };
  });

  watchEffect(() => {
    if (generateRadarOptions.value) {
      setOptions(generateRadarOptions.value);
    }
  });

  onMounted(() => {
    fetchAllPlayersData();
  });
</script>
