import type { AppRouteModule } from '@/router/types';

import { LAYOUT } from '@/router/constant';

const matchStats: AppRouteModule = {
  path: '/match-stats',
  name: 'matchStats',
  component: LAYOUT,
  redirect: '/match-stats/import',
  meta: {
    icon: 'ion:stats-chart-outline',
    title: '比赛技术统计',
    orderNo: 2,
    hideMenu: true,
    ignoreAuth: true,
  },
  children: [
    {
      path: 'import',
      name: 'matchStatsImport',
      component: () => import('@/views/floorball/matchStats/index.vue'),
      meta: {
        title: '导入比赛数据',
        icon: 'ion:cloud-upload-outline',
        ignoreAuth: true,
      },
    },
  ],
};

export default matchStats;
