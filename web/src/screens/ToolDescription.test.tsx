import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { ToolAdmin } from "../api";
import { ToolDescription } from "./ToolDescription";

function tool(overrides: Partial<ToolAdmin> = {}): ToolAdmin {
  return {
    id: "t1",
    server_id: "s1",
    tool_id: "calendar.events_list",
    name: "events_list",
    description: "Old text.",
    review_status: "approved",
    enabled: true,
    available: true,
    access: "read",
    risk_level: 0,
    definition_hash: "h1",
    pending_hash: null,
    ...overrides,
  };
}

describe("ToolDescription", () => {
  it("shows the approved text when nothing is pending", () => {
    render(<ToolDescription tool={tool()} />);
    expect(screen.getByText("Old text.")).toBeVisible();
    expect(screen.queryByText(/Changed by the provider/)).toBeNull();
  });

  it("shows the pending text that approval would accept, with the old one folded away", () => {
    render(
      <ToolDescription
        tool={tool({
          review_status: "changed",
          enabled: false,
          pending_hash: "h2",
          pending_definition: { description: "New <b>text</b>." },
        })}
      />,
    );
    expect(screen.getByText(/Changed by the provider/)).toBeVisible();
    // Rendered as plain text, never as markup.
    expect(screen.getByText("New <b>text</b>.")).toBeVisible();
    expect(screen.getByText("Old text.")).not.toBeVisible();
  });
});
