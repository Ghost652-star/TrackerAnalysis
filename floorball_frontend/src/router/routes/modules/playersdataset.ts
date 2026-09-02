import type { AppRouteModule } from '@/router/types';

import { LAYOUT } from '@/router/constant';

const dataCenter: AppRouteModule = {
  path: '/data-center',
  name: 'dataCenter',
  component: LAYOUT,
  redirect: '/data-center/matches',
  meta: {
    hideChildrenInMenu: false,
    icon: 'ant-design:database-outlined',
    title: '数据中心',
    orderNo: 0,
    ignoreAuth: true,
  },
  children: [
    {
      path: 'matches',
      name: 'matchCenterList',
      component: () => import('@/views/floorball/matchCenter/MatchList.vue'),
      meta: {
        title: '赛事管理',
        icon: 'ion:trophy-sharp',
        hideMenu: false,
        ignoreAuth: true,
      },
    },
    {
      path: 'players',
      name: 'playerCenterList',
      component: () => import('@/views/floorball/playerCenter/PlayerList.vue'),
      meta: {
        title: '球员管理',
        icon: 'ion:people-circle-sharp',
        hideMenu: false,
        ignoreAuth: true,
      },
    },
    {
      path: 'matches/:matchId',
      name: 'matchCenterDetail',
      component: () => import('@/views/floorball/matchCenter/MatchDetail.vue'),
      meta: { title: '赛事详情', hideMenu: true, ignoreAuth: true },
    },
    {
      path: 'players/:playerId',
      name: 'playerCenterDetail',
      component: () => import('@/views/floorball/playerCenter/PlayerDetail.vue'),
      meta: { title: '球员详情', hideMenu: true, ignoreAuth: true },
    },
    {
      path: 'players/:playerId/matches/:matchId',
      name: 'playerMatchCenterDetail',
      component: () => import('@/views/floorball/playerCenter/PlayerMatchDetail.vue'),
      meta: { title: '球员单场表现', hideMenu: true, ignoreAuth: true },
    },
  ],
};

export default dataCenter;
