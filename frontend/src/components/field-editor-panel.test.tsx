import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { FieldEditorPanel } from "./field-editor-panel";
import { matterDetail, readyTemplate } from "../test/fixtures";

describe("FieldEditorPanel", () => {
  it("renders choose placeholders and saves the updated selection", async () => {
    const onSave = vi.fn();
    const user = userEvent.setup();

    render(
      <FieldEditorPanel
        placeholder={readyTemplate.placeholders[1]}
        field={matterDetail.fields[1]}
        onSave={onSave}
      />,
    );

    await user.selectOptions(screen.getByRole("combobox", { name: /value/i }), "France");
    await user.click(screen.getByRole("button", { name: /save field decisions/i }));

    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        key: "governing_law",
        value: "France",
      }),
    );
  });

  it("renders fill placeholders with a text input", async () => {
    const onSave = vi.fn();
    const user = userEvent.setup();

    render(
      <FieldEditorPanel
        placeholder={readyTemplate.placeholders[0]}
        field={matterDetail.fields[0]}
        onSave={onSave}
      />,
    );

    const input = screen.getByRole("textbox", { name: /value/i });
    await user.clear(input);
    await user.type(input, "Atlas Buyer Ltd");
    await user.click(screen.getByRole("button", { name: /save field decisions/i }));

    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        key: "buyer_name",
        value: "Atlas Buyer Ltd",
      }),
    );
  });
});
