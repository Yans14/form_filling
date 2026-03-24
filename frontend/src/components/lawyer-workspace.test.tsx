import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { LawyerWorkspace } from "./lawyer-workspace";
import { lawyerUser, matterDetail, matterSummaries, readyTemplate } from "../test/fixtures";

describe("LawyerWorkspace", () => {
  it("renders the conversation timeline and placeholder counts", () => {
    render(
      <LawyerWorkspace
        user={lawyerUser}
        matters={matterSummaries}
        templates={[readyTemplate]}
        detail={matterDetail}
        activeMatterId="matter-1"
        onSelectMatter={vi.fn()}
        onCreateMatter={vi.fn().mockResolvedValue(undefined)}
        onSaveField={vi.fn().mockResolvedValue(undefined)}
        onLogout={vi.fn().mockResolvedValue(undefined)}
        onExtract={vi.fn().mockResolvedValue(undefined)}
        onGenerateFollowUp={vi.fn().mockResolvedValue(undefined)}
        onGenerateDraft={vi.fn().mockResolvedValue(undefined)}
        onDownloadDraft={vi.fn().mockResolvedValue(undefined)}
      />,
    );

    expect(screen.getByText("Extraction complete")).toBeInTheDocument();
    expect(screen.getAllByText(/Needs review/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Missing/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Resolved/i).length).toBeGreaterThan(0);
  });

  it("filters matters and emits selection callbacks", async () => {
    const onSelectMatter = vi.fn();
    const user = userEvent.setup();

    render(
      <LawyerWorkspace
        user={lawyerUser}
        matters={matterSummaries}
        templates={[readyTemplate]}
        detail={matterDetail}
        activeMatterId="matter-1"
        onSelectMatter={onSelectMatter}
        onCreateMatter={vi.fn().mockResolvedValue(undefined)}
        onSaveField={vi.fn().mockResolvedValue(undefined)}
        onLogout={vi.fn().mockResolvedValue(undefined)}
        onExtract={vi.fn().mockResolvedValue(undefined)}
        onGenerateFollowUp={vi.fn().mockResolvedValue(undefined)}
        onGenerateDraft={vi.fn().mockResolvedValue(undefined)}
        onDownloadDraft={vi.fn().mockResolvedValue(undefined)}
      />,
    );

    await user.type(screen.getByPlaceholderText(/search matters/i), "Oak");
    expect(screen.queryByRole("button", { name: /Project Cedar/i })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Project Oak/i }));
    expect(onSelectMatter).toHaveBeenCalledWith("matter-2");
  });

  it("opens the fields tab and surfaces the selected placeholder editor", async () => {
    const user = userEvent.setup();

    render(
      <LawyerWorkspace
        user={lawyerUser}
        matters={matterSummaries}
        templates={[readyTemplate]}
        detail={matterDetail}
        activeMatterId="matter-1"
        onSelectMatter={vi.fn()}
        onCreateMatter={vi.fn().mockResolvedValue(undefined)}
        onSaveField={vi.fn().mockResolvedValue(undefined)}
        onLogout={vi.fn().mockResolvedValue(undefined)}
        onExtract={vi.fn().mockResolvedValue(undefined)}
        onGenerateFollowUp={vi.fn().mockResolvedValue(undefined)}
        onGenerateDraft={vi.fn().mockResolvedValue(undefined)}
        onDownloadDraft={vi.fn().mockResolvedValue(undefined)}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Fields" }));
    expect(screen.getByRole("heading", { name: "Governing Law" })).toBeInTheDocument();
  });
});
