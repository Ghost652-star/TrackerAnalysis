import { defHttp } from '@/utils/http/axios';

enum Api {
  UPLOADVIDEO = '/api/upload/',
}

/**
 * @description: 视频上传、任务状态查询、结果获取等 API
 */

export const uploadVideoApi = (params: DemoParams) =>
  defHttp.get<DemoListGetResultModel>({
    url: Api.DEMO_LIST,
    params,
    headers: {
      // @ts-ignore
      ignoreCancelToken: true,
    },
  });
