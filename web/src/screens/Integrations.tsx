import { useCallback, useEffect, useState } from "react";

import { api, errorMessage, type GoogleProductKey, type Role, type ToolAdmin } from "../api";
import { GitHubConnections } from "./GitHubConnections";
import { CALENDAR, GMAIL, GoogleConnectionCard } from "./GoogleConnectionCard";

/** The product Google's sign-in came back for, and its fixed result code. */
export interface SignInResult {
  product: GoogleProductKey;
  code: string;
}

interface Props {
  workspaceId: string;
  role: Role;
  signInResult: SignInResult | null;
}

export function Integrations({ workspaceId, role, signInResult }: Props) {
  const [tools, setTools] = useState<ToolAdmin[]>([]);
  const [error, setError] = useState<string | null>(null);
  const isAdmin = role === "owner" || role === "admin";

  const loadTools = useCallback(async () => {
    try {
      setTools(await api.listTools(workspaceId));
      setError(null);
    } catch (caught) {
      setError(errorMessage(caught));
    }
  }, [workspaceId]);

  useEffect(() => {
    void loadTools();
  }, [loadTools]);

  return (
    <section className="integrations" aria-label="Integrations">
      <h1>Integrations</h1>
      <p className="page-intro">
        Connect the systems the assistant reads live, such as your mailbox, your calendar and GitHub. Every connection is read-only, and the
        assistant can use a tool only after an administrator approves it.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {[GMAIL, CALENDAR].map((product) => (
        <GoogleConnectionCard
          key={product.key}
          workspaceId={workspaceId}
          isAdmin={isAdmin}
          product={product}
          tools={tools}
          signInResult={signInResult?.product === product.key ? signInResult.code : null}
          onToolsChanged={loadTools}
        />
      ))}

      <GitHubConnections workspaceId={workspaceId} isAdmin={isAdmin} />
    </section>
  );
}
