import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import PodcastDetail from "../src/components/PodcastDetail";
import * as podcastApi from "../src/api/podcast";
import * as studyApi from "../src/api/study";

vi.mock("../src/api/podcast", () => ({ getSegmentById: vi.fn(), getEpisodeById: vi.fn(), getSegments: vi.fn(), getVocabulary: vi.fn() }));
vi.mock("../src/api/study", () => ({ getStudySources: vi.fn() }));
vi.mock("../src/components/transcript/InteractiveTranscript", () => ({ default: () => <div>Transcript</div> }));

const segments = [10, 20, 30].map((id, index) => ({
  id, user_id: 1, podcast_id: 2, start_time: index * 60, end_time: (index + 1) * 60,
  episode_title: "Episode", episode_author: "Author", episode_language: "ja" as const, transcript: null,
}));

function Location() {
  const location = useLocation();
  return <div data-testid="location">{location.pathname}{location.search}</div>;
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.stubGlobal("scrollTo", vi.fn());
  vi.mocked(podcastApi.getSegmentById).mockImplementation(async (id) => segments.find((segment) => segment.id === id)!);
  vi.mocked(podcastApi.getSegments).mockResolvedValue(segments);
  vi.mocked(podcastApi.getEpisodeById).mockResolvedValue({ id: 2, user_id: 1, title: "Episode", author: "Author", duration: 180, language: "ja", added_at: null, audio_location: "https://example.test/unsupported" });
  vi.mocked(podcastApi.getVocabulary).mockResolvedValue({ added_at: null, baseline_at: null, segments_with_text: 0, segment_count: 3, episode: null, segments: {} });
  vi.mocked(studyApi.getStudySources).mockResolvedValue([]);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function renderSegment(path: string) {
  render(<MemoryRouter initialEntries={[path]}><Location /><Routes><Route path="/podcasts/segments/:segmentId" element={<PodcastDetail />} /></Routes></MemoryRouter>);
}

describe("segment navigation", () => {
  it("moves between segments and disables the unavailable direction at each end", async () => {
    renderSegment("/podcasts/segments/10");
    const navigation = await screen.findByRole("navigation", { name: "Segment navigation" });
    expect((within(navigation).getByRole("button", { name: "← Previous segment" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(await within(navigation).findByRole("link", { name: "Next segment →" }));
    await waitFor(() => expect(screen.getByTestId("location").textContent).toBe("/podcasts/segments/20"));
    const middle = await screen.findByRole("navigation", { name: "Segment navigation" });
    const previous = await within(middle).findByRole("link", { name: "← Previous segment" });
    expect(previous.getAttribute("href")).toBe("/podcasts/segments/10");
    fireEvent.click(within(middle).getByRole("link", { name: "Next segment →" }));
    await waitFor(() => expect(screen.getByTestId("location").textContent).toBe("/podcasts/segments/30"));
    const last = await screen.findByRole("navigation", { name: "Segment navigation" });
    expect((within(last).getByRole("button", { name: "Next segment →" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(await within(last).findByRole("link", { name: "← Previous segment" }));
    await waitFor(() => expect(screen.getByTestId("location").textContent).toBe("/podcasts/segments/20"));
  });

  it("leaves saved sentence context behind when moving to another segment", async () => {
    renderSegment("/podcasts/segments/20?study_card=5&context=10");
    fireEvent.click(await screen.findByRole("link", { name: "Next segment →" }));
    await waitFor(() => expect(screen.getByTestId("location").textContent).toBe("/podcasts/segments/30"));
  });

  it("reports when the segment list cannot be loaded", async () => {
    vi.mocked(podcastApi.getSegments).mockRejectedValue(new Error("offline"));
    renderSegment("/podcasts/segments/20");
    expect(await screen.findByText("Could not load segment navigation.")).toBeTruthy();
  });
});
