export interface MatchSummary {
  matchId: number;
  matchDate: string;
  venue: string;
  teamAName: string;
  teamBName: string;
  teamAScore: number;
  teamBScore: number;
  statsImported: boolean;
  videoTaskCount: number;
  completedVideoTaskCount: number;
  videoStatus: 'none' | 'processing' | 'completed';
}

export async function fetchMatchCenterList() {
  const response = await fetch('/api/matches');
  if (!response.ok) throw new Error('获取赛事列表失败');
  return response.json() as Promise<{ matches: MatchSummary[] }>;
}

export async function fetchMatchCenterDetail(matchId: number) {
  const response = await fetch(`/api/matches/${matchId}/detail`);
  if (!response.ok) throw new Error('获取赛事详情失败');
  return response.json();
}

export async function deleteMatchCenter(matchId: number) {
  const response = await fetch(`/api/matches/${matchId}`, { method: 'DELETE' });
  if (!response.ok) throw new Error('删除赛事失败');
  return response.json();
}

export async function fetchPlayerCenterList() {
  const response = await fetch('/api/player-profiles');
  if (!response.ok) throw new Error('获取球员列表失败');
  return response.json();
}

export async function fetchPlayerCenterDetail(playerId: number) {
  const response = await fetch(`/api/player-profiles/${playerId}`);
  if (!response.ok) throw new Error('获取球员详情失败');
  return response.json();
}

export async function fetchPlayerMatchCenterDetail(playerId: number, matchId: number) {
  const response = await fetch(`/api/player-profiles/${playerId}/matches/${matchId}`);
  if (!response.ok) throw new Error('获取球员单场表现失败');
  return response.json();
}

export async function updatePlayerProfile(playerId: number, payload: { playerName: string; teamName: string; confirmed?: boolean }) {
  const response = await fetch(`/api/player-profiles/${playerId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error('保存球员档案失败');
  return response.json();
}
