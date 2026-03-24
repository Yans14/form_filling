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
      />,
    );

    await user.click(screen.getByText("Broken Template"));
    expect(screen.getByText("Invalid JSON document.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /download json/i }));
    expect(onDownloadArtifact).toHaveBeenCalledWith("layout_invalid", "json");
  });
});
