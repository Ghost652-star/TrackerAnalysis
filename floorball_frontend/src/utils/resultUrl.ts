const RESULTS_MARKER = '/results';

/** Backend stores absolute filesystem paths; convert to a fetchable URL. */
export function getResultUrlPath(imageUrl: string): string {
  if (!imageUrl) return '';
  const normalized = imageUrl.replace(/\\/g, '/');
  const index = normalized.toLowerCase().indexOf(RESULTS_MARKER);
  if (index === -1) return '';
  return `http://127.0.0.1:8001${normalized.substring(index)}`;
}
