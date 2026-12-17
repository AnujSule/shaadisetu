import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

describe("App health check", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders backend health details returned by /api/v1/health", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "ok",
          service: "ShaadiSetu API",
          version: "0.1.0",
          environment: "local",
          storage_backend: "memory",
          python_version: "3.11.18",
          timestamp: "2026-12-17T11:00:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("ShaadiSetu API")).toBeInTheDocument();
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/health",
      expect.objectContaining({
        headers: expect.objectContaining({
          "Content-Type": "application/json",
        }),
      })
    );
    expect(screen.getByText("memory")).toBeInTheDocument();
    expect(screen.getByText("3.11.18")).toBeInTheDocument();
  });

  it("shows an error alert when the health endpoint fails", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new Error("Connection refused"));

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Connection refused");
    });
  });
});
