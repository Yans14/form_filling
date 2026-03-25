import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { AdminLayoutWorkspace } from "./admin-layout-workspace";
import { adminUser, invalidTemplate, readyTemplate } from "../test/fixtures";

describe("AdminLayoutWorkspace", () => {
  it("shows invalid JSON health and supports artifact downloads", async () => {
    const onDownloadArtifact = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();

    render(
      <AdminLayoutWorkspace
        user={adminUser}
        templates={[readyTemplate, invalidTemplate]}
        onLogout={vi.fn().mockResolvedValue(undefined)}
        onDownloadArtifact={onDownloadArtifact}
        onSaveSchema={vi.fn().mockResolvedValue(undefined)}
        onApproveSchema={vi.fn().mockResolvedValue(undefined)}
      />,
    );

    await user.click(screen.getByText("Broken Template"));
    expect(screen.getByText("Invalid JSON document.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /download json/i }));
    expect(onDownloadArtifact).toHaveBeenCalledWith("layout_invalid", "json");
  });

  it("allows schema review save and approval actions", async () => {
    const onSaveSchema = vi.fn().mockResolvedValue(undefined);
    const onApproveSchema = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();

    render(
      <AdminLayoutWorkspace
        user={adminUser}
        templates={[readyTemplate]}
        onLogout={vi.fn().mockResolvedValue(undefined)}
        onDownloadArtifact={vi.fn().mockResolvedValue(undefined)}
        onSaveSchema={onSaveSchema}
        onApproveSchema={onApproveSchema}
      />,
    );

    await user.clear(screen.getByDisplayValue("Stock Purchase Agreement"));
    await user.type(screen.getByRole("textbox", { name: /template name/i }), "Reviewed SPA");
    await user.click(screen.getByRole("button", { name: /save review/i }));
    expect(onSaveSchema).toHaveBeenCalledWith(
      "layout_stock_purchase",
      expect.objectContaining({
        template_name: "Reviewed SPA",
      }),
    );

    await user.click(screen.getByRole("button", { name: /approve schema/i }));
    expect(onApproveSchema).toHaveBeenCalledWith("layout_stock_purchase");
  });
});
