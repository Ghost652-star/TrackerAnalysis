import type { AppRouteModule } from '@/router/types';

import { LAYOUT } from '@/router/constant';

const settings: AppRouteModule = {
  path: '/settings',
  name: 'Settings',
  component: LAYOUT,
  redirect: '/settings/system',
  meta: {
    hideChildrenInMenu: false,
    icon: 'ion:settings-outline',
    title: '系统设置',
    orderNo: 100,
    ignoreAuth: true,
  },
  children: [
    {
      path: '/settings/system',
      name: 'SystemSettings',
      component: () => import('@/views/floorball/settings/index.vue'),
      meta: {
        title: 'API 配置',
        icon: 'ant-design:key-outlined',
        hideMenu: false,
        ignoreAuth: true,
      },
    },
  ],
};

export default settings;
