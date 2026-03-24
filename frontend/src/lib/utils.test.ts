import { describe, expect, it } from "vitest";

import { buildChecklistCounts, buildPlaceholderChecklist, classifyPlaceholderCheck } from "./utils";
import { matterDetail, readyTemplate } from "../test/fixtures";

describe("placeholder checklist helpers", () => {
  it("classifies green, yellow, and red placeholder states", () => {
    const buyer = classifyPlaceholderCheck(readyTemplate.placeholders[0], matterDetail.fields[0]);
    const law = classifyPlaceholderCheck(readyTemplate.placeholders[1], matterDetail.fields[1]);
    const price = classifyPlaceholderCheck(readyTemplate.placeholders[2], matterDetail.fields[2]);

    expect(buyer.tone).toBe("green");
    expect(law.tone).toBe("yellow");
    expect(price.tone).toBe("red");
  });

  it("builds checklist counts from a matter detail payload", () => {
    const checklist = buildPlaceholderChecklist(matterDetail);
    expect(buildChecklistCounts(checklist)).toEqual({
      green: 1,
      yellow: 1,
      red: 1,
    });
  });
});
