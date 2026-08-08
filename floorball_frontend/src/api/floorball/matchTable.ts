import { defHttp } from '@/utils/http/axios';

export interface AssociationRow {
  annotationId: string;
  trackId: number;
  frameId: number;
  role: string;
  trackImage: string;
  frameImage: string;
  tlwh: number[] | string;
  matchedPlayerId: number | null;
  matchedPlayerName: string | null;
  matchedPlayerPhoto: string | null;
  matchedPlayerRole: string | null;
  isMatched: boolean;
  filteredPlayers?: any[];
}

export interface AssociationTableResp {
  task_id: string;
  rows: AssociationRow[];
  all_players: any[];
}

export function fetchAssociationTable(taskId: string) {
  return defHttp.get<AssociationTableResp>({
    url: `/api/task/${taskId}/association_table`,
  });
}

export function updateAssociation(taskId: string, trackId: number, playerId: number | null) {
  if (playerId === null) {
    // 取消关联：传 0 后端会保留？此处直接 delete
    return defHttp.delete({
      url: `/api/task/${taskId}/association/${trackId}`,
    });
  }
  const form = new FormData();
  form.append('track_id', String(trackId));
  form.append('player_id', String(playerId));
  return defHttp.post({
    url: `/api/task/${taskId}/associate_database`,
    data: form,
    headers: { 'Content-Type': 'multipart/form-data' },
  });
}
