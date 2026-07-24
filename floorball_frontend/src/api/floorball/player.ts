import { defHttp } from '@/utils/http/axios';
import { GetPlayerModel } from './model/playerModel';

enum Api {
  Player = '/api/playerdata',
}

/** 添加新球员 */
export const addPlayerApi = (params: GetPlayerModel) =>
  defHttp.post<any>({
    url: Api.Player,
    params,
    headers: {
      ignoreCancelToken: true,
    },
  });

/** 删除指定球员 */
export const deletePlayerApi = (id: number) =>
  defHttp.delete<any>({
    url: `${Api.Player}/${id}`,
    headers: {
      ignoreCancelToken: true,
    },
  });

/** 更新球员信息 */
export const updatePlayerApi = (id: number, params: GetPlayerModel) =>
  defHttp.put<any>({
    url: `${Api.Player}/${id}`,
    data: params,
    headers: {
      ignoreCancelToken: true,
    },
  });

/** 获取单个球员 */
export const getPlayerApi = (id: number) =>
  defHttp.delete<any>({
    url: `${Api.Player}/${id}`,
    headers: {
      ignoreCancelToken: true,
    },
  });

/** 获取全部球员列表 */
export const getAllPlayerApi = () =>
  defHttp.delete<any>({
    url: Api.Player,
    headers: {
      ignoreCancelToken: true,
    },
  });
