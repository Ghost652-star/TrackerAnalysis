<template>
  <div class="p-4 player-dashboard">
    <!-- 加载状态 -->
    <div v-if="loading" class="loading-container">
      <a-spin size="large" />
    </div>
    <!-- 加载完成状态 -->
    <template v-else>
      <!-- 运动员信息卡片 -->
      <a-row :gutter="16" class="mb-4">
        <a-col :span="24">
          <a-card :bordered="false" title="运动员表现仪表板">
            <Descriptions :column="{ xs: 1, sm: 2, md: 3 }" size="small">
              <Descriptions.Item label="运动员 ID">{{ playerId }}</Descriptions.Item>
              <Descriptions.Item label="运动员姓名">{{ playerName }}</Descriptions.Item>
              <Descriptions.Item label="总比赛场数">{{ playerResults.length }}</Descriptions.Item>
            </Descriptions>
          </a-card>
        </a-col>
      </a-row>

      <!-- 关键绩效指标卡片 -->
      <div class="md:flex enter-y">
        <Card
          size="small"
          title="平均移动距离"
          class="ant-card css-n9spb6 ant-card-bordered ant-card-small md:w-1/4 w-full !md:mt-0 !md:mr-4"
        >
          <template #extra>
            <Tag color="green">{{ '每场' }}</Tag>
          </template>
          <div class="py-4 px-4 flex justify-between items-center">
            <CountTo
              suffix=" 米"
              :startVal="1"
              :endVal="averageTotalMovement"
              class="text-2xl"
              :decimals="2"
              :duration="1000"
            />
            <Icon icon="ri:run-fill" :size="40" />
          </div>
          <div class="p-2 px-4 flex justify-between">
            <span>总移动距离</span>
            <CountTo
              suffix=" 米"
              :startVal="1"
              :endVal="totalDistance"
              :decimals="2"
              :duration="1000"
            />
          </div>
        </Card>

        <Card
          size="small"
          title="平均转向次数"
          class="ant-card css-n9spb6 ant-card-bordered ant-card-small md:w-1/4 w-full !md:mt-0 !md:mr-4 !mt-4"
        >
          <template #extra>
            <Tag color="green">{{ '每场' }}</Tag>
          </template>
          <div class="py-4 px-4 flex justify-between items-center">
            <CountTo
              suffix=" 次"
              :startVal="1"
              :endVal="averageDirectionChanges"
              class="text-2xl"
              :decimals="0"
              :duration="1000"
            />
            <Icon icon="ri:direction-line" :size="40" />
          </div>
          <div class="p-2 px-4 flex justify-between">
            <span>总转向次数</span>
            <CountTo
              suffix=" 次"
              :startVal="1"
              :endVal="totalDirectionChanges"
              :decimals="2"
              :duration="1000"
            />
          </div>
        </Card>

        <Card
          size="small"
          title="平均高强度时长"
          class="ant-card css-n9spb6 ant-card-bordered ant-card-small md:w-1/4 w-full !md:mt-0 !md:mr-4 !mt-4"
        >
          <template #extra>
            <Tag color="green">{{ '每场' }}</Tag>
          </template>
          <div class="py-4 px-4 flex justify-between items-center">
            <CountTo
              suffix=" 分钟"
              :startVal="1"
              :endVal="averageHighIntensityTime"
              class="text-2xl"
              :decimals="2"
              :duration="1000"
            />
            <Icon icon="ri:fire-line" :size="40" />
          </div>
          <div class="p-2 px-4 flex justify-between">
            <span>总高强度时长</span>
            <CountTo
              suffix=" 分钟"
              :startVal="1"
              :endVal="totalHighIntensityTime"
              :decimals="2"
              :duration="1000"
            />
          </div>
        </Card>

        <Card
          size="small"
          title="平均最高速度"
          class="ant-card css-n9spb6 ant-card-bordered ant-card-small md:w-1/4 w-full !md:mt-0 !md:mr-4 !mt-4"
        >
          <template #extra>
            <Tag color="green">{{ '每场' }}</Tag>
          </template>
          <div class="py-4 px-4 flex justify-between items-center">
            <CountTo
              :suffix="` ${speedUnit}`"
              :startVal="1"
              :endVal="averageMaxSpeed"
              class="text-2xl"
              :decimals="2"
              :duration="1000"
            />
            <Icon icon="ri:dashboard-line" :size="40" />
          </div>
          <div class="p-2 px-4 flex justify-between">
            <span>最高速度</span>
            <CountTo
              :suffix="` ${speedUnit}`"
              :startVal="1"
              :endVal="maxSpeed"
              :decimals="2"
              :duration="1000"
            />
          </div>
        </Card>
      </div>

      <Divider />

      <Card :tab-list="tabList" :active-tab-key="activeTab" @tab-change="onTabChange">
        <!-- 速度加速度曲线 -->
        <template v-if="activeTab === 'speed'">
          <SpeedsPlots :player-results="playerResults" />
        </template>

        <!-- 不同指标柱状图 -->
        <template v-if="activeTab === 'movement'">
          <MovementPlots :player-results="playerResults" metric="total_movement" />
        </template>

        <template v-if="activeTab === 'direction'">
          <MovementPlots :player-results="playerResults" metric="change_direction" />
        </template>

        <template v-if="activeTab === 'intensity'">
          <MovementPlots :player-results="playerResults" metric="high_intensity" />
        </template>

        <template v-if="activeTab === 'max_speed'">
          <MovementPlots :player-results="playerResults" metric="max_speed" />
        </template>

        <template v-if="activeTab === 'compare'">
          <PlayerRadarChart :player-id="playerId" />
        </template>

        <template v-if="activeTab === 'spatial'">
          <div v-if="!playerResults.length" class="text-gray-500 text-center py-8">
            暂无比赛数据，请先完成视频分析并在 Step3 关联球员
          </div>
          <template v-else>
            <Select
              v-model:value="selectedTaskId"
              :options="gameOptions"
              style="width: 360px"
              placeholder="选择比赛"
            />
            <Row :gutter="16" class="mt-4">
              <Col :xs="24" :md="12">
                <Card title="活动热力图" size="small">
                  <div class="image-container">
                    <img
                      v-if="selectedResult?.heat_map_path"
                      :src="selectedResult.heat_map_path"
                      alt="活动热力图"
                      class="responsive-image"
                    />
                    <Empty v-else description="暂无热力图" />
                  </div>
                </Card>
              </Col>
              <Col :xs="24" :md="12">
                <Card title="运动轨迹" size="small">
                  <div class="image-container">
                    <img
                      v-if="selectedResult?.track_path"
                      :src="selectedResult.track_path"
                      alt="运动轨迹"
                      class="responsive-image"
                    />
                    <Empty v-else description="暂无轨迹图" />
                  </div>
                </Card>
              </Col>
            </Row>
          </template>
        </template>
      </Card>

      <Divider />
    </template>
  </div>
</template>

<script setup lang="ts">
  import { ref, onMounted, computed } from 'vue';
  import { useMessage } from '@/hooks/web/useMessage';
  import { Card, Divider, Descriptions, Tag, Select, Row, Col, Empty } from 'ant-design-vue';
  import { getPlayerResults, getPlayerInfo } from '@/views/floorball/athletesData/api/player';
  import { usePlayerStats } from '@/views/floorball/athletesData/hooks/usePlayerStats';
  import { CountTo } from '@/components/CountTo';
  import Icon from '@/components/Icon/Icon.vue';
  import SpeedsPlots from './SpeedsPlots.vue';
  import MovementPlots from './MovementPlots.vue';
  import PlayerRadarChart from './PlayerRadarChart.vue';
  import { getResultUrlPath } from '@/utils/resultUrl';
  import { SPEED_UNIT, enrichPlayerResult } from '@/views/floorball/athletesData/utils/playerMetrics';

  const speedUnit = SPEED_UNIT;
  const activeTab = ref('speed');
  const tabList = [
    { key: 'speed', tab: '速度曲线' },
    { key: 'movement', tab: '移动距离' },
    { key: 'direction', tab: '转向次数' },
    { key: 'intensity', tab: '高强度时间' },
    { key: 'max_speed', tab: '最大速度' },
    { key: 'spatial', tab: '热力图与轨迹' },
    { key: 'compare', tab: '综合对比' },
  ];

  function onTabChange(key) {
    activeTab.value = key;
  }

  const props = defineProps({
    playerId: {
      type: Number,
      required: true,
    },
  });

  const { createMessage } = useMessage();
  const loading = ref(true);

  interface PlayerResult {
    task_id?: string;
    contest_name?: string;
    speed_list?: string;
    acceleration_list?: string;
    heat_map_path?: string;
    track_path?: string;
    parsedSpeedList?: number[];
    parsedAccelerationList?: number[];
    [key: string]: any;
  }

  const playerResults = ref<PlayerResult[]>([]);
  const playerName = ref('');
  const selectedTaskId = ref<string>('');

  const gameOptions = computed(() =>
    playerResults.value.map((result) => ({
      value: result.task_id,
      label: result.contest_name || result.task_id,
    })),
  );

  const selectedResult = computed(() =>
    playerResults.value.find((result) => result.task_id === selectedTaskId.value),
  );

  async function enrichTaskLabels(results: PlayerResult[]) {
    return Promise.all(
      results.map(async (result) => {
        if (!result.task_id) return result;
        try {
          const response = await fetch(`/api/task/${result.task_id}`);
          if (!response.ok) return result;
          const task = await response.json();
          result.contest_name = task.contestName || result.task_id;
        } catch {
          result.contest_name = result.task_id;
        }
        return result;
      }),
    );
  }

  // 从自定义钩子获取数据统计方法
  const {
    totalDistance,
    averageTotalMovement,
    totalDirectionChanges,
    averageDirectionChanges,
    totalHighIntensityTime,
    averageHighIntensityTime,
    maxSpeed,
    averageMaxSpeed,
  } = usePlayerStats(playerResults);

  // 获取运动员比赛数据
  const fetchPlayerResults = async () => {
    loading.value = true;
    try {
      const data = await getPlayerResults(props.playerId);
      if (data && Array.isArray(data)) {
        const mapped = data.map((result) => {
          const enriched = enrichPlayerResult(result);
          if (enriched.heat_map_path && typeof enriched.heat_map_path === 'string') {
            enriched.heat_map_path = getResultUrlPath(enriched.heat_map_path);
          }
          if (enriched.track_path && typeof enriched.track_path === 'string') {
            enriched.track_path = getResultUrlPath(enriched.track_path);
          }
          if (!enriched.task_id) {
            enriched.task_id = '';
          }
          return enriched;
        });
        playerResults.value = await enrichTaskLabels(mapped);
        selectedTaskId.value = playerResults.value[0]?.task_id || '';
      } else {
        playerResults.value = [];
        createMessage.warning('未找到该运动员的数据');
      }
    } catch (error) {
      console.error('获取运动员数据失败:', error);
      createMessage.error('获取运动员数据失败');
      playerResults.value = [];
    } finally {
      loading.value = false;
    }
  };

  // 初始化组件
  onMounted(() => {
    // 查询运动员数据
    getPlayerInfo(props.playerId)
      .then((data) => {
        playerName.value = data.playerName;
      })
      .catch((error) => {
        console.error('获取运动员信息失败: ', error);
        createMessage.error('获取运动员信息失败');
      });
    fetchPlayerResults();
  });
</script>

<style scoped>
  .player-dashboard {
    padding: 16px;
  }

  .loading-container {
    display: flex;
    align-items: center;
    justify-content: center;
    height: 400px;
  }

  .mb-4 {
    margin-bottom: 16px;
  }

  .selected-row {
    background-color: #e6f7ff;
  }

  .image-container {
    display: flex;
    align-items: center;
    justify-content: center;
    min-height: 200px;
    margin: 16px 0;
  }

  .responsive-image {
    max-width: 100%;
    max-height: 400px;
    object-fit: contain;
  }

  :deep(.ant-card-head) {
    min-height: 48px;
  }

  :deep(.ant-descriptions-item-label) {
    font-weight: bold;
  }
</style>
