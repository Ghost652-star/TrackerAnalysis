<template>
  <div ref="chartRef" class="radar"></div>
</template>

<script lang="ts" setup>
  import { computed, ref, watchEffect } from 'vue';
  import type { Ref } from 'vue';
  import { useECharts } from '@/hooks/web/useECharts';
  import { maxOfList, parseNumericList } from '@/views/floorball/athletesData/utils/playerMetrics';

  const props = defineProps<{ result: Record<string, any>; title: string }>();
  const chartRef = ref<HTMLDivElement | null>(null);
  const { setOptions } = useECharts(chartRef as Ref<HTMLDivElement>);
  const metrics = computed(() => ({
    distance: Number(props.result?.totalMovement || 0),
    turns: Number(props.result?.changeDirectionTimes || 0),
    intensity: Number(props.result?.highIntensityRunningTime || 0),
    speed: maxOfList(parseNumericList(props.result?.speedList)),
    acceleration: maxOfList(parseNumericList(props.result?.accelerationList)),
  }));

  watchEffect(() => {
    const value = metrics.value;
    setOptions({
      title: { text: props.title, left: 'center', textStyle: { fontSize: 14 } },
      tooltip: {
        formatter: () => `跑动 ${value.distance.toFixed(1)} 米<br/>转向 ${value.turns} 次<br/>高强度 ${value.intensity.toFixed(1)} 秒<br/>最大速度 ${value.speed.toFixed(2)} m/s<br/>最大加速度 ${value.acceleration.toFixed(2)} m/s²`,
      },
      radar: {
        center: ['50%', '55%'], radius: '62%', splitNumber: 4,
        indicator: [
          { name: '跑动距离', max: Math.max(value.distance, 100) },
          { name: '转向次数', max: Math.max(value.turns, 10) },
          { name: '高强度时间', max: Math.max(value.intensity, 30) },
          { name: '最大速度', max: Math.max(value.speed, 3) },
          { name: '最大加速度', max: Math.max(value.acceleration, 2) },
        ],
      },
      series: [{ type: 'radar', data: [{ value: [value.distance, value.turns, value.intensity, value.speed, value.acceleration], areaStyle: { color: 'rgba(22, 119, 255, 0.25)' }, lineStyle: { color: '#1677ff' } }] }],
    });
  });
</script>

<style scoped>.radar { width: 100%; height: 360px; }</style>
