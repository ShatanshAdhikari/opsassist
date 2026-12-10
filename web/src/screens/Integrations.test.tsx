import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, type GoogleProductKey, type GoogleStatus, type ToolAdmin } from "../api";
import { Integrations, type SignInResult } from "./Integrations";

const connected: GoogleStatus = {
  configured: true,
  connected: true,
  connection_id: "c1",
  address: "me@example.test",
  health: "healthy",
  last_error_code: null,
  last_verified_at: "2026-11-04T00:00:00Z",
};

const notConnected: GoogleStatus = { ...connected, connected: false, connection_id: null, address: null, health: null };

const pendingTool: ToolAdmin = {
  id: "t1",
  server_id: "s-gmail",
  tool_id: "gmail.threads_search",
  name: "threads_search",
  description: "Search this person's mailbox.",
  review_status: "pending",
  enabled: false,
  available: true,
  access: "write",
  risk_level: 3,
  definition_hash: "abc",
  pending_hash: null,
};

const calendarTool: ToolAdmin = {
  ...pendingTool,
  id: "t2",
  server_id: "s-cal",
  tool_id: "calendar.events_list",
  name: "events_list",
  description: "List events on this person's own Google Calendar.",
};

function show(
  gmail: Partial<GoogleStatus> = {},
  tools: ToolAdmin[] = [],
  signInResult: SignInResult | null = null,
  role: "owner" | "member" = "owner",
  calendar: Partial<GoogleStatus> = notConnected,
) {
  const statuses: Record<GoogleProductKey, GoogleStatus> = {
    gmail: { ...connected, ...gmail },
    calendar: { ...connected, ...calendar },
  };
  vi.spyOn(api, "googleStatus").mockImplementation(async (_ws, product) => statuses[product]);
  vi.spyOn(api, "listTools").mockResolvedValue(tools);
  vi.spyOn(api, "listConnections").mockResolvedValue([]);
  vi.spyOn(api, "listToolServers").mockResolvedValue([]);
  render(<Integrations workspaceId="w1" role={role} signInResult={signInResult} />);
}

const card = (name: "Gmail" | "Google Calendar") => within(screen.getByRole("article", { name }));

beforeEach(() => vi.restoreAllMocks());

describe("Integrations", () => {
  it("offers to connect when nothing is connected", async () => {
    show(notConnected);
    expect(await screen.findByRole("button", { name: "Connect Gmail" })).toBeInTheDocument();
    expect(card("Gmail").getByText("Not connected")).toBeInTheDocument();
  });

  it("says when the server is not set up, without offering to connect", async () => {
    show({ configured: false, connected: false });
    expect(await screen.findByText(/Gmail is not set up on this server/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Connect Gmail" })).toBeNull();
  });

  it("never shows an expired sign-in as connected", async () => {
    show({ health: "unavailable", last_error_code: "reauthorization_required" });
    expect(await screen.findByText("Needs attention")).toBeInTheDocument();
    const gmail = card("Gmail");
    expect(gmail.queryByText("Connected")).toBeNull();
    expect(gmail.getByRole("alert")).toHaveTextContent(/expired or was revoked. Connect again to continue. Nothing reads your mail/);
    expect(gmail.getByRole("button", { name: "Connect again" })).toBeInTheDocument();
  });

  it("shows a fixed message for a sign-in result and ignores unknown text", async () => {
    show({}, [], { product: "gmail", code: "<img src=x onerror=alert(1)>" });
    expect(await screen.findByText("Google sign-in did not complete.")).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
  });

  it("explains a refused grant", async () => {
    show(notConnected, [], { product: "gmail", code: "wrong_scope" });
    expect(await screen.findByText(/than read-only mail, so the grant was given back/)).toBeInTheDocument();
  });

  it("asks before disconnecting and reports what Google confirmed", async () => {
    show();
    const disconnect = vi.spyOn(api, "disconnectGoogle").mockResolvedValue({ revoked_at_provider: true });
    await userEvent.click(await card("Gmail").findByRole("button", { name: "Disconnect" }));
    expect(disconnect).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Revoke and disconnect" }));
    expect(disconnect).toHaveBeenCalledWith("w1", "gmail", false);
    expect(await screen.findByText(/Gmail is disconnected, and Google confirmed access is revoked/)).toBeInTheDocument();
  });

  it("does not claim revocation when Google could not confirm it", async () => {
    show();
    const disconnect = vi
      .spyOn(api, "disconnectGoogle")
      .mockRejectedValueOnce(new ApiError(503, "tool_unavailable", "Google could not confirm the revocation.", null))
      .mockResolvedValueOnce({ revoked_at_provider: false });
    await userEvent.click(await card("Gmail").findByRole("button", { name: "Disconnect" }));
    await userEvent.click(screen.getByRole("button", { name: "Revoke and disconnect" }));
    await userEvent.click(await screen.findByRole("button", { name: /Remove anyway/ }));
    await waitFor(() => expect(disconnect).toHaveBeenLastCalledWith("w1", "gmail", true));
    expect(await screen.findByText(/did not confirm the revocation/)).toBeInTheDocument();
    expect(screen.queryByText(/Google confirmed/)).toBeNull();
  });

  it("lets an admin approve a tool by its exact definition", async () => {
    show({}, [pendingTool]);
    const approve = vi.spyOn(api, "approveReadTool").mockResolvedValue(pendingTool);
    await userEvent.click(await screen.findByRole("button", { name: "Approve threads_search as read-only" }));
    expect(approve).toHaveBeenCalledWith("w1", pendingTool);
  });

  it("tells a member an admin must approve, with no approve button", async () => {
    show({}, [pendingTool], null, "member");
    expect(await screen.findByText(/administrator must approve/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Approve/ })).toBeNull();
  });
});

describe("Google Calendar", () => {
  it("is offered as its own connection", async () => {
    show(notConnected);
    const calendar = card("Google Calendar");
    expect(await calendar.findByRole("button", { name: "Connect Google Calendar" })).toBeInTheDocument();
    expect(calendar.getByText(/separate sign-in from Gmail/)).toBeInTheDocument();
  });

  it("starts the calendar sign-in, not the mail one", async () => {
    show(notConnected);
    const authorize = vi.spyOn(api, "authorizeGoogle").mockRejectedValue(new ApiError(503, "x", "stop here", null));
    await userEvent.click(await card("Google Calendar").findByRole("button", { name: "Connect Google Calendar" }));
    expect(authorize).toHaveBeenCalledWith("w1", "calendar");
  });

  it("shows its sign-in result only on its own card", async () => {
    show(notConnected, [], { product: "calendar", code: "connected" });
    expect(await card("Google Calendar").findByText("Google Calendar is connected.")).toBeInTheDocument();
    expect(card("Gmail").queryByText(/is connected\./)).toBeNull();
  });

  it("lists only calendar tools on the calendar card", async () => {
    show({}, [pendingTool, calendarTool], null, "owner", connected);
    const calendar = card("Google Calendar");
    expect(await calendar.findByRole("button", { name: "Approve events_list as read-only" })).toBeInTheDocument();
    expect(calendar.queryByText("threads_search")).toBeNull();
    expect(card("Gmail").queryByText("events_list")).toBeNull();
  });

  it("names a switched-off API instead of blaming the sign-in", async () => {
    show(notConnected, [], null, "owner", { ...connected, health: "unavailable", last_error_code: "api_not_enabled" });
    const alert = await card("Google Calendar").findByRole("alert");
    expect(alert).toHaveTextContent(/Google Calendar API is switched off/);
  });

  it("disconnects only the calendar", async () => {
    show({}, [], null, "owner", connected);
    const disconnect = vi.spyOn(api, "disconnectGoogle").mockResolvedValue({ revoked_at_provider: true });
    await userEvent.click(await card("Google Calendar").findByRole("button", { name: "Disconnect" }));
    await userEvent.click(screen.getByRole("button", { name: "Revoke and disconnect" }));
    expect(disconnect).toHaveBeenCalledWith("w1", "calendar", false);
  });
});
