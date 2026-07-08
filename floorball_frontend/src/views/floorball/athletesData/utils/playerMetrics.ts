/** 与后端 speed_list 一致：像素位移/帧率，前端统一标注为 m/s */
export const SPEED_UNIT = 'm/s';
export const ACCELERATION_UNIT = 'm/s²';

export function parseNumericList(raw: unknown): number[] {
  if (Array.isArray(raw)) {
    return raw.map((v) => Number(v)).filter((v) => !Number.isNaN(v));
  }
  if (typeof raw === 'string' && raw.trim()) {
    try {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        return parsed.map((v) => Number(v)).filter((v) => !Number.isNaN(v));
      }
    } catch {
      return [];
    }
  }
  return [];
}

export function maxOfList(values: number[]): number {
  if (!values.length) return 0;
  return Math.max(...values);
}

export interface RawPlayerResultRow {
  total_movement?: number;
  change_direction_times?: number;
  high_intensity_running_time?: number;
  speed_list?: string | number[];
  acceleration_list?: string | number[];
}

export function enrichPlayerResult<T extends RawPlayerResultRow>(result: T) {
  const parsedSpeedList = parseNumericList(result.speed_list);
  const parsedAccelerationList = parseNumericList(result.acceleration_list);
  return {
    ...result,
    parsedSpeedList,
    parsedAccelerationList,
  };
}
