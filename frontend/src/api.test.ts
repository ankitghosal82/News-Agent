import { afterEach, describe, expect, it, vi } from "vitest";

import { createResearch, downloadExport } from "./api";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("research API client", () => {
  it("surfaces API validation details when a research request fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Enter a longer topic." }), {
          status: 422,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(
      createResearch({ topic: "x", depth: "quick", newsletter_type: "topic" }),
    ).rejects.toThrow("Enter a longer topic.");
  });

  it("does not report a successful download when the API rejects the export", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Report is not ready to export." }), {
          status: 409,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(downloadExport("session-123", "pdf")).rejects.toThrow(
      "Report is not ready to export.",
    );
  });
});
