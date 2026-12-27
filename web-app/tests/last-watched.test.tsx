import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import PodcastDetail from "../src/components/PodcastDetail";
import PodcastSegments from "../src/components/PodcastSegments";
import * as api from "../src/api/podcast";
import { getLastWatched, saveLastWatched } from "../src/utils/lastWatched";

vi.mock("../src/api/podcast", () => ({
  getEpisodeById: vi.fn(), getSegmentById: vi.fn(), getSegments: vi.fn(), getVocabulary: vi.fn(),
  getLastWatchedPosition: vi.fn(), updateLastWatchedPosition: vi.fn(),
}));
vi.mock("../src/components/transcript/InteractiveTranscript", () => ({ default: () => null }));
vi.mock("../src/components/YouTubeSegmentPlayer", () => ({
  default: ({ onPlaybackStart }: { onPlaybackStart: () => void }) => <button onClick={onPlaybackStart}>Play</button>,
}));

const episode = { id: 2, user_id: 1, title: "Episode", author: "Author", duration: 180,
  language: "ja" as const, added_at: null, audio_location: "https://youtu.be/abcdefghijk" };
const segments = [10, 20, 30].map((id, index) => ({ id, user_id: 1, podcast_id: 2,
  start_time: index * 60, end_time: (index + 1) * 60, episode_title: "Episode",
  episode_author: "Author", episode_language: "ja" as const, transcript: null }));
const legacyKey = `last-watched:1:2:${episode.audio_location}`;
let serverPosition: number | null;

beforeEach(() => {
  vi.resetAllMocks();
  serverPosition = null;
  vi.mocked(api.getEpisodeById).mockResolvedValue(episode);
  vi.mocked(api.getSegmentById).mockImplementation(async (id) => segments.find((segment) => segment.id === id)!);
  vi.mocked(api.getSegments).mockResolvedValue(segments);
  vi.mocked(api.getVocabulary).mockResolvedValue({ added_at: null, baseline_at: null, segments_with_text: 0, segment_count: 3, episode: null, segments: {} });
  vi.mocked(api.getLastWatchedPosition).mockImplementation(async () => serverPosition);
  vi.mocked(api.updateLastWatchedPosition).mockImplementation(async (_id, position, onlyIfEmpty) => {
    if (!onlyIfEmpty || serverPosition === null) serverPosition = position;
    return serverPosition;
  });
});
afterEach(() => { cleanup(); localStorage.clear(); });

describe("last watched", () => {
  it("saves playback to the account and refreshes an already open segment list on focus", async () => {
    render(<MemoryRouter initialEntries={["/podcasts/2"]}><Routes><Route path="/podcasts/:podcastId" element={<PodcastSegments />} /></Routes></MemoryRouter>);
    await screen.findByRole("link", { name: /Segment 3/ });
    expect(screen.queryByText("Last watched")).toBeNull();
    render(<MemoryRouter initialEntries={["/podcasts/segments/20"]}><Routes><Route path="/podcasts/segments/:segmentId" element={<PodcastDetail />} /></Routes></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "Play" }));
    await waitFor(() => expect(serverPosition).toBe(60));
    fireEvent.focus(window);
    const link = await screen.findByRole("link", { name: /Segment 2/ });
    await waitFor(() => expect(within(link).getByText("Last watched")).toBeTruthy());
  });

  it("imports a local marker only when the account has no marker", async () => {
    localStorage.setItem(legacyKey, "60");
    expect(await getLastWatched(episode)).toBe(60);
    expect(api.updateLastWatchedPosition).toHaveBeenCalledWith(2, 60, true);
    expect(localStorage.getItem(legacyKey)).toBeNull();
    localStorage.setItem(legacyKey, "0");
    serverPosition = 120;
    expect(await getLastWatched(episode)).toBe(120);
    expect(serverPosition).toBe(120);
  });

  it("does not overwrite a marker saved while an old local marker is being imported", async () => {
    localStorage.setItem(legacyKey, "60");
    vi.mocked(api.updateLastWatchedPosition).mockImplementationOnce(async (_id, _position, onlyIfEmpty) => {
      serverPosition = 120;
      expect(onlyIfEmpty).toBe(true);
      return serverPosition;
    });
    expect(await getLastWatched(episode)).toBe(120);
    expect(localStorage.getItem(legacyKey)).toBeNull();
  });

  it("reports a failed playback sync", async () => {
    vi.mocked(api.updateLastWatchedPosition).mockRejectedValueOnce(new Error("offline"));
    render(<MemoryRouter initialEntries={["/podcasts/segments/20"]}><Routes><Route path="/podcasts/segments/:segmentId" element={<PodcastDetail />} /></Routes></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "Play" }));
    expect(await screen.findByText("Could not sync last watched. Play the segment again to retry.")).toBeTruthy();
  });

  it("keeps the local marker if import fails and serializes rapid playback updates", async () => {
    localStorage.setItem(legacyKey, "60");
    vi.mocked(api.updateLastWatchedPosition).mockRejectedValueOnce(new Error("offline"));
    await expect(getLastWatched(episode)).rejects.toThrow("offline");
    expect(localStorage.getItem(legacyKey)).toBe("60");
    let resolveFirst!: (position: number | null) => void;
    vi.mocked(api.updateLastWatchedPosition).mockImplementationOnce(() => new Promise((resolve) => { resolveFirst = resolve; }));
    const first = saveLastWatched(episode, 60);
    const second = saveLastWatched(episode, 120);
    await waitFor(() => expect(resolveFirst).toBeDefined());
    resolveFirst(60);
    await Promise.all([first, second]);
    expect(serverPosition).toBe(120);
    expect(localStorage.getItem(legacyKey)).toBeNull();
  });
});
