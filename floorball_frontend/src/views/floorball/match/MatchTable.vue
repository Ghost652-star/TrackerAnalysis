<template>
  <PageWrapper contentBackground contentClass="p-4">
    <div class="match-table-page">
      <div class="header">
        <h2>球员匹配对照表</h2>
        <p class="subtitle">
          系统自动匹配失败的行，红色高亮，请手动选择对应球员。
        </p>
      </div>

      <div class="toolbar">
        <a-input
          v-model:value="trackSearch"
          placeholder="按 track_id 搜索"
          style="width: 200px"
        />
        <a-input
          v-model:value="playerSearch"
          placeholder="按球员姓名搜索"
          style="width: 200px"
        />
        <a-select
          v-model:value="filterStatus"
          style="width: 160px"
          :options="[
            { value: 'all', label: '全部' },
            { value: 'matched', label: '已匹配' },
            { value: 'unmatched', label: '未匹配' },
          ]"
        />
        <a-button type="primary" @click="reload">刷新</a-button>
      </div>

      <a-table
        :columns="columns"
        :data-source="filteredRows"
        :row-key="(r) => r.annotationId"
        :pagination="{ pageSize: 20 }"
        :loading="loading"
        row-class-name="match-row"
      >
        <!-- 视频里截取的图 -->
        <template #bodyCell="{ column, record }">
          <template v-if="column.dataIndex === 'trackImage'">
            <img
              :src="record.trackImage"
              alt="track"
              class="thumb"
              @error="onImgError"
            />
          </template>

          <template v-else-if="column.dataIndex === 'role'">
            <a-tag :color="roleColor(record.role)">
              {{ record.role }}
            </a-tag>
          </template>

          <template v-else-if="column.dataIndex === 'matched'">
            <a-tag v-if="record.isMatched" color="green">已匹配</a-tag>
            <a-tag v-else color="red">未匹配</a-tag>
          </template>

          <template v-else-if="column.dataIndex === 'playerSelect'">
            <div class="player-cell">
              <img
                v-if="record.matchedPlayerPhoto"
                :src="record.matchedPlayerPhoto"
                alt="player"
                class="thumb-small"
              />
              <a-select
                :value="record.matchedPlayerId"
                placeholder="请选择球员"
                show-search
                :filter-option="filterPlayer"
                style="width: 240px"
                allow-clear
                @change="(val) => onPlayerChange(record, val)"
              >
                <a-select-option
                  v-for="p in record.filteredPlayers"
                  :key="p.playerId"
                  :value="p.playerId"
                >
                  <div class="player-option">
                    <img :src="p.playerPhoto" class="thumb-tiny" alt="" />
                    <span>{{ p.playerName }}</span>
                    <span class="role">{{ p.playerRole }}</span>
                  </div>
                </a-select-option>
              </a-select>
            </div>
          </template>
        </template>
      </a-table>
    </div>
  </PageWrapper>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue';
import { Select as ASelect, SelectOption as ASelectOption } from 'ant-design-vue';
import { PageWrapper } from '@/components/Page';
import { useRoute } from 'vue-router';
import { useMessage } from '@/hooks/web/useMessage';
import { fetchAssociationTable, updateAssociation } from '@/api/floorball/matchTable';

const route = useRoute();
const { createMessage } = useMessage();
const taskId = computed(() => (route.query.taskId as string) || '');

const loading = ref(false);
const rows = ref<any[]>([]);
const allPlayers = ref<any[]>([]);
const trackSearch = ref('');
const playerSearch = ref('');
const filterStatus = ref<'all' | 'matched' | 'unmatched'>('all');

const columns = [
  { title: '视频截图', dataIndex: 'trackImage', width: 120 },
  { title: 'Track ID', dataIndex: 'trackId', width: 80 },
  { title: '角色', dataIndex: 'role', width: 110 },
  { title: '匹配状态', dataIndex: 'matched', width: 100 },
  { title: '对应球员', dataIndex: 'playerSelect', key: 'playerSelect' },
];

const reload = async () => {
  if (!taskId.value) {
    createMessage.warning('缺少 taskId');
    return;
  }
  loading.value = true;
  try {
    const resp = await fetchAssociationTable(taskId.value);
    // 过滤：只保留同角色队的球员给每行
    rows.value = (resp.rows || []).map((r: any) => ({
      ...r,
      filteredPlayers: allPlayers.value.filter(
        (p: any) => !p.playerRole || p.playerRole === r.role
      ),
    }));
  } catch (e) {
    createMessage.error('加载列表失败');
  } finally {
    loading.value = false;
  }
};

const filteredRows = computed(() => {
  return rows.value.filter((r) => {
    if (trackSearch.value && !String(r.trackId).includes(trackSearch.value)) {
      return false;
    }
    if (
      playerSearch.value &&
      r.matchedPlayerName &&
      !r.matchedPlayerName.toLowerCase().includes(playerSearch.value.toLowerCase())
    ) {
      return false;
    }
    if (filterStatus.value === 'matched' && !r.isMatched) return false;
    if (filterStatus.value === 'unmatched' && r.isMatched) return false;
    return true;
  });
});

const roleColor = (role: string) => {
  if (!role) return 'default';
  if (role.includes('Red')) return 'red';
  if (role.includes('Blue')) return 'blue';
  if (role.includes('Referee')) return 'orange';
  return 'default';
};

const onImgError = (e: any) => {
  e.target.style.opacity = '0.3';
};

const filterPlayer = (input: string, option: any) => {
  return option.children[0]?.children?.some?.((c: any) =>
    String(c.text || c).toLowerCase().includes(input.toLowerCase())
  );
};

const onPlayerChange = async (record: any, playerId: number | null) => {
  try {
    if (playerId === null) {
      // 取消关联：直接 setMatchedPlayerId 为 null
      record.matchedPlayerId = null;
      record.matchedPlayerName = null;
      record.matchedPlayerPhoto = null;
      record.isMatched = false;
      createMessage.success('已取消关联');
      return;
    }
    await updateAssociation(taskId.value, record.trackId, playerId);
    const p = allPlayers.value.find((x: any) => x.playerId === playerId);
    if (p) {
      record.matchedPlayerId = p.playerId;
      record.matchedPlayerName = p.playerName;
      record.matchedPlayerPhoto = p.playerPhoto;
      record.isMatched = true;
    }
    createMessage.success('关联已更新');
  } catch (e) {
    createMessage.error('更新失败');
  }
};

onMounted(async () => {
  // 加载球员列表
  const resp = await fetch('/api/playerdata').then((r) => r.json()).catch(() => []);
  allPlayers.value = resp || [];
  await reload();
});
</script>

<style scoped>
.match-table-page {
  max-width: 1400px;
  margin: 0 auto;
}
.header h2 {
  font-size: 22px;
  font-weight: 600;
  margin-bottom: 4px;
}
.subtitle {
  color: #888;
  margin-bottom: 16px;
}
.toolbar {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
  align-items: center;
}
.thumb {
  width: 80px;
  height: 60px;
  object-fit: cover;
  border-radius: 4px;
  border: 1px solid #eee;
}
.thumb-small {
  width: 32px;
  height: 32px;
  object-fit: cover;
  border-radius: 4px;
  margin-right: 8px;
}
.thumb-tiny {
  width: 24px;
  height: 24px;
  object-fit: cover;
  border-radius: 50%;
  margin-right: 6px;
  vertical-align: middle;
}
.player-cell {
  display: flex;
  align-items: center;
}
.player-option {
  display: flex;
  align-items: center;
}
.player-option .role {
  margin-left: 8px;
  color: #888;
  font-size: 12px;
}
:deep(.match-row) td {
  vertical-align: middle;
}
</style>
