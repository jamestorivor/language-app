import type { EpisodeResponse } from "../contracts/podcast";
import { getLastWatchedPosition, updateLastWatchedPosition } from "../api/podcast";

const pending = new Map<number, Promise<number | null>>();

function storageKey(episode: EpisodeResponse): string {
  return `last-watched:${episode.user_id}:${episode.id}:${episode.audio_location}`;
}

function legacyPosition(episode: EpisodeResponse): number | null {
  try {
    const value = window.localStorage.getItem(storageKey(episode));
    if (value === null || value.trim() === "") return null;
    const position = Number(value);
    return Number.isFinite(position) && position >= 0 && position < episode.duration ? position : null;
  } catch {
    return null;
  }
}

function clearLegacyPosition(episode: EpisodeResponse): void {
  try { window.localStorage.removeItem(storageKey(episode)); } catch { /* Storage is optional. */ }
}

export function saveLastWatched(episode: EpisodeResponse, segmentStart: number): Promise<number | null> {
  // Preserve playback order when several segments are opened in quick succession.
  const previous = pending.get(episode.id);
  const request = (previous ? previous.catch(() => null) : Promise.resolve(null))
    .then(() => updateLastWatchedPosition(episode.id, segmentStart))
    .then((position) => { clearLegacyPosition(episode); return position; });
  pending.set(episode.id, request);
  void request.finally(() => { if (pending.get(episode.id) === request) pending.delete(episode.id); }).catch(() => {});
  return request;
}

export async function getLastWatched(episode: EpisodeResponse): Promise<number | null> {
  await pending.get(episode.id)?.catch(() => null);
  let position = await getLastWatchedPosition(episode.id);
  const legacy = legacyPosition(episode);
  if (position === null && legacy !== null) {
    // The server checks this condition atomically, so old browser data cannot
    // overwrite a newer marker saved by another session.
    position = await updateLastWatchedPosition(episode.id, legacy, true);
  }
  clearLegacyPosition(episode);
  return position;
}
