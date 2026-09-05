<template>
  <div v-loading="loading" class="matching-page">
    <a-alert
      type="info"
      show-icon
      :message="matchTitle"
      description="先点击左侧一张视频识别图片，再点击右侧本场对应球员，最后点击“确认配对”。Track ID 只属于本次视频任务，不会写入球员档案。"
    />

    <div class="matching-columns">
      <section class="panel">
        <h3>视频识别出的球员</h3>
        <p class="panel-hint">选择一张图片</p>
        <div class="track-grid">
          <button
            v-for="track in tracks"
            :key="track.trackId"
            class="track-card"
            :class="{ selected: selectedTrackId === track.trackId, matched: track.matchPlayerStatId }"
            @click="selectedTrackId = track.trackId"
          >
            <img :src="track.trackImage" :alt="`Track ${track.trackId}`" />
            <span>{{ track.matchPlayerStatId ? '已配对' : '未配对' }}</span>
          </button>
        </div>
      </section>

      <section class="panel">
        <h3>本场比赛球员</h3>
        <p class="panel-hint">选择对应的真实球员</p>
        <div class="player-list">
          <button
            v-for="player in players"
            :key="player.id"
            class="player-row"
            :class="{ selected: selectedPlayerStatId === player.id }"
            :disabled="isOccupied(player.id) && selectedPlayerStatId !== player.id"
            @click="selectedPlayerStatId = player.id"
          >
            <span>{{ player.teamName }} · #{{ player.jerseyNumber || '-' }} {{ player.playerName || '未命名球员' }}</span>
            <span>{{ player.points }} 分</span>
          </button>
        </div>
      </section>
    </div>

    <div class="actions">
      <a-button type="primary" :disabled="!selectedTrackId || !selectedPlayerStatId" @click="confirmMatch">
        确认配对
      </a-button>
      <a-button :disabled="!selectedTrackId || !selectedTrack?.matchPlayerStatId" @click="cancelMatch">
        取消当前配对
      </a-button>
      <a-button type="primary" danger :loading="finalizing" @click="finalize">
        配对完成，生成报告
      </a-button>
    </div>
  </div>
</template>

<script lang="ts" setup>
  import { computed, onMounted, ref } from 'vue';
  import { useMessage } from '@/hooks/web/useMessage';

  const props = defineProps<{ taskId: string }>();
  const emit = defineEmits(['next']);
  const { createMessage } = useMessage();
  const loading = ref(false);
  const finalizing = ref(false);
  const match = ref<any>(null);
  const period = ref<number | null>(null);
  const tracks = ref<any[]>([]);
  const players = ref<any[]>([]);
  const selectedTrackId = ref<number | null>(null);
  const selectedPlayerStatId = ref<number | null>(null);

  const matchTitle = computed(() => {
    if (!match.value) return '正在读取赛事与球员名单';
    return `${match.value.teamAName} ${match.value.teamAScore} : ${match.value.teamBScore} ${match.value.teamBName} · 第${period.value}节`;
  });
  const selectedTrack = computed(() => tracks.value.find((item) => item.trackId === selectedTrackId.value));

  function isOccupied(statId: number) {
    return tracks.value.some(
      (track) => track.matchPlayerStatId === statId && track.trackId !== selectedTrackId.value,
    );
  }

  async function load() {
    loading.value = true;
    try {
      const response = await fetch(`/api/task/${props.taskId}/matching`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || '读取配对数据失败');
      match.value = data.match;
      period.value = data.period;
      tracks.value = data.tracks || [];
      players.value = data.players || [];
      selectedTrackId.value = tracks.value[0]?.trackId ?? null;
      selectedPlayerStatId.value = null;
    } catch (error: any) {
      createMessage.error(error?.message || '读取配对数据失败');
    } finally {
      loading.value = false;
    }
  }

  async function confirmMatch() {
    if (!selectedTrackId.value || !selectedPlayerStatId.value) return;
    const response = await fetch(`/api/task/${props.taskId}/track-match-player`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ trackId: selectedTrackId.value, matchPlayerStatId: selectedPlayerStatId.value }),
    });
    const data = await response.json();
    if (!response.ok) {
      createMessage.error(data.detail || '配对失败');
      return;
    }
    const track = tracks.value.find((item) => item.trackId === selectedTrackId.value);
    if (track) track.matchPlayerStatId = selectedPlayerStatId.value;
    createMessage.success('配对已保存');
    selectedPlayerStatId.value = null;
  }

  async function cancelMatch() {
    if (!selectedTrackId.value) return;
    const response = await fetch(`/api/task/${props.taskId}/association/${selectedTrackId.value}`, { method: 'DELETE' });
    if (!response.ok) {
      createMessage.error('取消配对失败');
      return;
    }
    const track = tracks.value.find((item) => item.trackId === selectedTrackId.value);
    if (track) track.matchPlayerStatId = null;
    createMessage.success('已取消配对');
  }

  async function finalize() {
    finalizing.value = true;
    try {
      const response = await fetch(`/api/task/${props.taskId}/finalize-matching`, { method: 'POST' });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || '无法启动报告生成');
      createMessage.success('已开始生成已配对球员的报告');
      emit('next');
    } catch (error: any) {
      createMessage.error(error?.message || '无法启动报告生成');
    } finally {
      finalizing.value = false;
    }
  }

  onMounted(load);
</script>

<style lang="less" scoped>
  .matching-page { display: grid; gap: 16px; max-width: 1280px; margin: 0 auto; }
  .matching-columns { display: grid; grid-template-columns: minmax(0, 1fr) minmax(360px, 0.9fr); gap: 16px; }
  .panel { min-height: 500px; padding: 16px; border: 1px solid #e5e7eb; border-radius: 8px; background: #fff; }
  h3 { margin: 0; font-size: 16px; }
  .panel-hint { margin: 6px 0 12px; color: rgb(0 0 0 / 45%); font-size: 13px; }
  .track-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); gap: 12px; }
  .track-card, .player-row { border: 1px solid #e5e7eb; border-radius: 6px; background: #fff; cursor: pointer; }
  .track-card { padding: 6px; text-align: left; }
  .track-card img { display: block; width: 100%; height: 150px; object-fit: cover; background: #f3f4f6; }
  .track-card span { display: block; margin-top: 6px; text-align: center; font-size: 12px; }
  .track-card.selected, .player-row.selected { border-color: #1677ff; box-shadow: 0 0 0 2px rgb(22 119 255 / 15%); }
  .track-card.matched { border-color: #52c41a; }
  .player-list { display: grid; gap: 8px; }
  .player-row { display: flex; justify-content: space-between; gap: 12px; width: 100%; padding: 10px 12px; text-align: left; }
  .player-row:disabled { cursor: not-allowed; color: rgb(0 0 0 / 25%); background: #fafafa; }
  .actions { display: flex; justify-content: center; gap: 12px; }
  @media (max-width: 900px) { .matching-columns { grid-template-columns: 1fr; } }
</style>
