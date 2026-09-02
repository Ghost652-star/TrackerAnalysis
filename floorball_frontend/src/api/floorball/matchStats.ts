import { defHttp } from '@/utils/http/axios';

export interface MatchSummary {
  matchId: number;
  matchDate: string;
  venue: string;
  teamAName: string;
  teamBName: string;
  teamAScore: number;
  teamBScore: number;
}

export function fetchMatches() {
  return defHttp.get<{ matches: MatchSummary[] }>({ url: '/api/matches' });
}

export function fetchMatchPlayers(matchId: number) {
  return defHttp.get<{ match: MatchSummary; players: Record<string, unknown>[] }>({
    url: `/api/matches/${matchId}/players`,
  });
}
