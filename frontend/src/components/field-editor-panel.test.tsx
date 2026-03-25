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

  it("renders choose-fill placeholders and saves the combined value", async () => {
    const onSave = vi.fn();
    const user = userEvent.setup();

    render(
      <FieldEditorPanel
        placeholder={{
          key: "limit_currency_amount",
          label: "Limit Currency and Amount",
          description: "Select the currency and provide the amount.",
          input_mode: "choose_fill",
          kind: "currency",
          options: ["SGD", "USD"],
          fill_label: "Amount",
        }}
        field={{
          key: "limit_currency_amount",
          value: "USD 1000000",
          found: true,
          confidence: 88,
          status: "filled",
          evidence_quote: "limit USD 1000000",
          notes: "",
        }}
        onSave={onSave}
      />,
    );

    await user.selectOptions(screen.getByRole("combobox", { name: /choice/i }), "SGD");
    const amountInput = screen.getByRole("textbox", { name: /amount/i });
    await user.clear(amountInput);
    await user.type(amountInput, "2500000");
    await user.click(screen.getByRole("button", { name: /save field decisions/i }));

    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        key: "limit_currency_amount",
        value: "SGD 2500000",
      }),
    );
  });
});
