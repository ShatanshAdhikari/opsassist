import { useCallback, useEffect, useState } from "react";

import { ApiError, api, errorMessage, type GoogleProductKey, type GoogleStatus, type ToolAdmin } from "../api";
import { ToolDescription } from "./ToolDescription";

/** What differs between Google products on this screen. Everything else is shared. */
export interface GoogleProductInfo {
  key: GoogleProductKey;
  label: string;
  summary: string;
  accountLabel: string;
  /** What "read-only" means for this product, as in "different access than read-only mail". */
  readOnlyWhat: string;
  /** Said when a failure means nothing was read, as in "No mail was read." */
  nothingRead: string;
  /** Said while a sign-in has expired, as in "Nothing reads your mail until you do." */
  untilReconnect: string;
  toolPattern: RegExp;
  approveNote: string;
}

export const GMAIL: GoogleProductInfo = {
  key: "gmail",
  label: "Gmail",
  summary:
    "Read-only access to your own mailbox. It cannot send, delete or label mail, and nobody else in this workspace can use it, including admins.",
  accountLabel: "Mailbox",
  readOnlyWhat: "read-only mail",
  nothingRead: "No mail was read.",
  untilReconnect: "Nothing reads your mail until you do.",
  toolPattern: /^gmail[-.]/,
  approveNote: "Approving does not let you read anyone else's mail.",
};

export const CALENDAR: GoogleProductInfo = {
  key: "calendar",
  label: "Google Calendar",
  summary:
    "Read-only access to your own main calendar. It cannot create, change or answer events, and nobody else in this workspace can use it, including admins. It is a separate sign-in from Gmail, so either can be disconnected alone.",
  accountLabel: "Calendar",
  readOnlyWhat: "a read-only calendar",
  nothingRead: "No events were read.",
  untilReconnect: "Nothing reads your calendar until you do.",
  toolPattern: /^calendar[-.]/,
  approveNote: "Approving does not let you read anyone else's calendar.",
};

/** What came back from Google's sign-in page. Fixed codes, so nothing from the URL is displayed. */
function signInText(product: GoogleProductInfo, code: string): { text: string; good: boolean } {
  const results: Record<string, { text: string; good: boolean }> = {
    connected: { text: `${product.label} is connected.`, good: true },
    denied: { text: "Google sign-in was cancelled, so nothing changed.", good: false },
    invalid_state: { text: "That sign-in link was old or not yours. Please try connecting again.", good: false },
    not_permitted: { text: `Your role in this workspace cannot connect ${product.label}.`, good: false },
    exchange_failed: { text: "Google did not complete the sign-in. Please try again.", good: false },
    wrong_scope: {
      text: `Google granted different access than ${product.readOnlyWhat}, so the grant was given back and nothing was connected.`,
      good: false,
    },
    no_refresh_token: {
      text: "Google did not allow lasting access. Remove this app in your Google account, then connect again.",
      good: false,
    },
    google_unavailable: { text: "Google could not be reached, so nothing was connected.", good: false },
    already_connected: { text: `Someone in this workspace has already connected this ${product.accountLabel.toLowerCase()}.`, good: false },
  };
  return results[code] ?? { text: "Google sign-in did not complete.", good: false };
}

function errorText(product: GoogleProductInfo, code: string): string {
  const texts: Record<string, string> = {
    reauthorization_required: `Your Google sign-in expired or was revoked. Connect again to continue. ${product.untilReconnect}`,
    credential_rejected: "Google refused this connection. Connect again to continue.",
    api_not_enabled: `The ${product.label} API is switched off in the Google Cloud project this server uses. An operator must enable it (docs/GMAIL_SETUP.md), then check the connection again.`,
  };
  return texts[code] ?? `The last attempt failed (${code}). ${product.nothingRead}`;
}

interface Props {
  workspaceId: string;
  isAdmin: boolean;
  product: GoogleProductInfo;
  tools: ToolAdmin[];
  signInResult: string | null;
  onToolsChanged: () => Promise<void>;
}

export function GoogleConnectionCard({ workspaceId, isAdmin, product, tools, signInResult, onToolsChanged }: Props) {
  const [status, setStatus] = useState<GoogleStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [offerForce, setOfferForce] = useState(false);
  const result = signInResult ? signInText(product, signInResult) : null;

  const load = useCallback(async () => {
    try {
      setStatus(await api.googleStatus(workspaceId, product.key));
      setError(null);
    } catch (caught) {
      setError(errorMessage(caught));
    }
  }, [workspaceId, product.key]);

  useEffect(() => {
    void load();
  }, [load]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await action();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(false);
    }
  }

  const connect = () =>
    run(async () => {
      const { authorization_url: url } = await api.authorizeGoogle(workspaceId, product.key);
      window.location.assign(url);
    });

  const verify = () =>
    run(async () => {
      const outcome = await api.verifyGoogle(workspaceId, product.key);
      setMessage(outcome.verified ? "The connection works." : "The connection does not work. See below.");
      await load();
    });

  const disconnect = (force: boolean) =>
    run(async () => {
      try {
        const outcome = await api.disconnectGoogle(workspaceId, product.key, force);
        setMessage(
          outcome.revoked_at_provider
            ? `${product.label} is disconnected, and Google confirmed access is revoked.`
            : `${product.label} is removed here, but Google did not confirm the revocation. Remove this app in your Google account too.`,
        );
        setConfirming(false);
        setOfferForce(false);
        await load();
        await onToolsChanged();
      } catch (caught) {
        if (caught instanceof ApiError && caught.status === 503) setOfferForce(true);
        throw caught;
      }
    });

  const approve = (tool: ToolAdmin) =>
    run(async () => {
      await api.approveReadTool(workspaceId, tool);
      await onToolsChanged();
    });

  const problem = status?.last_error_code ?? null;
  const healthy = status?.connected && !problem;
  const own = tools.filter((tool) => product.toolPattern.test(tool.tool_id));
  const needsReview = own.filter((tool) => tool.review_status !== "approved" || !tool.enabled);

  return (
    <article className="integration-card" aria-label={product.label}>
      <header>
        <h2>{product.label}</h2>
        {status && (
          <span className={`badge badge-${healthy ? "good" : status.connected ? "bad" : "neutral"}`}>
            {healthy ? "Connected" : status.connected ? "Needs attention" : "Not connected"}
          </span>
        )}
      </header>
      <p>{product.summary}</p>
      {result && (
        <p role="status" className={result.good ? "notice-good" : "error"}>
          {result.text}
        </p>
      )}
      {message && <p role="status">{message}</p>}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}

      {!status ? (
        !error && <p className="muted">Loading…</p>
      ) : !status.configured ? (
        <p role="status">{product.label} is not set up on this server yet. See docs/GMAIL_SETUP.md.</p>
      ) : !status.connected ? (
        <button type="button" disabled={busy} onClick={() => void connect()}>
          Connect {product.label}
        </button>
      ) : (
        <>
          <dl>
            <dt>{product.accountLabel}</dt>
            <dd>{status.address}</dd>
            <dt>Last verified</dt>
            <dd>{status.last_verified_at ? new Date(status.last_verified_at).toLocaleString() : "Never"}</dd>
          </dl>
          {problem && (
            <p role="alert" className="error">
              {errorText(product, problem)}
            </p>
          )}
          <div className="row">
            <button type="button" className="secondary" disabled={busy} onClick={() => void connect()}>
              Connect again
            </button>
            <button type="button" className="secondary" disabled={busy} onClick={() => void verify()}>
              Check connection
            </button>
            {!confirming && (
              <button type="button" className="ghost" disabled={busy} onClick={() => setConfirming(true)}>
                Disconnect
              </button>
            )}
          </div>
          {confirming && (
            <div role="group" aria-label={`Confirm disconnecting ${product.label}`} className="confirm">
              <p>This revokes access at Google. Answers that used it will be withheld.</p>
              <div className="row">
                <button type="button" className="danger" disabled={busy} onClick={() => void disconnect(false)}>
                  Revoke and disconnect
                </button>
                {offerForce && (
                  <button type="button" className="danger" disabled={busy} onClick={() => void disconnect(true)}>
                    Remove anyway, without confirmation from Google
                  </button>
                )}
                <button
                  type="button"
                  className="ghost"
                  disabled={busy}
                  onClick={() => {
                    setConfirming(false);
                    setOfferForce(false);
                  }}
                >
                  Keep connected
                </button>
              </div>
            </div>
          )}

          <h3>Tools</h3>
          {needsReview.length > 0 && !isAdmin && (
            <p role="status">An administrator must approve these tools before the assistant can use this connection.</p>
          )}
          {needsReview.length > 0 && isAdmin && (
            <p role="status">The assistant cannot use these until you approve them as read-only. {product.approveNote}</p>
          )}
          <ul className="tool-list">
            {own.map((tool) => {
              const approved = tool.review_status === "approved" && tool.enabled;
              return (
                <li key={tool.id}>
                  <span className={`badge badge-${approved ? "good" : "neutral"}`}>{approved ? "Approved" : "Awaiting approval"}</span>{" "}
                  <strong>{tool.name}</strong>
                  <ToolDescription tool={tool} />
                  {!approved && isAdmin && (
                    <button type="button" className="secondary" disabled={busy} onClick={() => void approve(tool)}>
                      Approve {tool.name} as read-only
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </article>
  );
}
