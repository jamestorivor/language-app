import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { StudyLanguageProvider } from "../src/StudyLanguageProvider";

beforeEach(() => { vi.useFakeTimers(); vi.spyOn(console, "error").mockImplementation(() => {}); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

function show() {
  return render(<StudyLanguageProvider><p>Profile loaded</p></StudyLanguageProvider>);
}

it("retries database and network failures while loading and recovers without a refresh", async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(Response.json({ detail: "Database temporarily unavailable" }, { status: 503 }))
    .mockRejectedValueOnce(new TypeError("Network unavailable"))
    .mockResolvedValueOnce(Response.json({ learning_language: "ja", onboarding_required: false }));
  vi.stubGlobal("fetch", fetcher);
  show();
  await act(async () => {});
  expect(screen.getByRole("status").textContent).toContain("trying again");
  expect(screen.queryByRole("alert")).toBeNull();
  await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
  expect(fetcher).toHaveBeenCalledTimes(2);
  await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
  expect(fetcher).toHaveBeenCalledTimes(3);
  expect(screen.getByText("Profile loaded")).toBeTruthy();
});

it("stops after bounded retries and allows the user to try again", async () => {
  let available = false;
  const fetcher = vi.fn(async () => available
    ? Response.json({ learning_language: "en", onboarding_required: false })
    : Response.json({ detail: "Database temporarily unavailable" }, { status: 503 }));
  vi.stubGlobal("fetch", fetcher);
  show();
  await act(async () => {});
  await act(async () => { await vi.advanceTimersByTimeAsync(15000); });
  expect(fetcher).toHaveBeenCalledTimes(5);
  expect(screen.getByRole("alert").textContent).toContain("temporarily unavailable");
  expect(screen.getByRole("button", { name: "Refresh page" })).toBeTruthy();
  available = true;
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Try again" })); });
  expect(fetcher).toHaveBeenCalledTimes(6);
  expect(screen.getByText("Profile loaded")).toBeTruthy();
});

it("does not retry an authentication configuration error or a client error", async () => {
  const fetcher = vi.fn().mockResolvedValueOnce(Response.json({ detail: "Authentication is not configured" }, { status: 503 }));
  vi.stubGlobal("fetch", fetcher);
  const view = show();
  await act(async () => {});
  expect(screen.getByRole("alert").textContent).toContain("not configured for sign-in");
  await act(async () => { await vi.advanceTimersByTimeAsync(20000); });
  expect(fetcher).toHaveBeenCalledTimes(1);
  view.unmount();
  fetcher.mockResolvedValueOnce(new Response("", { status: 401 }));
  show();
  await act(async () => {});
  expect(screen.getByRole("alert").textContent).toContain("Could not connect");
  await act(async () => { await vi.advanceTimersByTimeAsync(20000); });
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it("cancels scheduled retries when the provider unmounts", async () => {
  const fetcher = vi.fn().mockResolvedValue(new Response("", { status: 500 }));
  vi.stubGlobal("fetch", fetcher);
  const view = show();
  await act(async () => {});
  view.unmount();
  await act(async () => { await vi.advanceTimersByTimeAsync(20000); });
  expect(fetcher).toHaveBeenCalledTimes(1);
});
