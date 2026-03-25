import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { DocumentsPanel } from "./documents-panel";
import { matterDetail } from "../test/fixtures";

describe("DocumentsPanel", () => {
  it("offers tracked changes generation and labels tracked drafts clearly", async () => {
    const user = userEvent.setup();
    const onGenerateDraft = vi.fn();

    render(
      <DocumentsPanel
        detail={{
          ...matterDetail,
          drafts: [
            {
              ...matterDetail.drafts[0],
              id: "draft-tracked",
              filename: "project-cedar-tracked.docx",
              status: "tracked",
            },
          ],
        }}
        onExtract={vi.fn()}
        onGenerateFollowUp={vi.fn()}
        onGenerateDraft={onGenerateDraft}
        onDownloadDraft={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: /generate tracked changes/i }));
    expect(onGenerateDraft).toHaveBeenCalledWith("tracked");
    expect(screen.getByText(/tracked changes ·/i)).toBeInTheDocument();
  });
});
