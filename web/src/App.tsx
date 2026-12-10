import { useCallback, useEffect, useState } from "react";

import { ApiError, api, errorMessage, type Me } from "./api";
import { Assistant } from "./screens/Assistant";
import { Integrations, type SignInResult } from "./screens/Integrations";
import { Knowledge } from "./screens/Knowledge";
import { Login } from "./screens/Login";

type Screen = "assistant" | "knowledge" | "integrations";

const initialQuery = new URLSearchParams(window.location.search);

/** Google's sign-in returns `?gmail=<code>` or `?calendar=<code>`. */
function readSignInResult(query: URLSearchParams): SignInResult | null {
  for (const product of ["gmail", "calendar"] as const) {
    const code = query.get(product);
    if (code) return { product, code };
  }
  return null;
}

export function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [state, setState] = useState<"loading" | "anonymous" | "ready" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [workspaceId, setWorkspaceId] = useState<string | null>(null);
  const [screen, setScreen] = useState<Screen>(initialQuery.get("screen") === "integrations" ? "integrations" : "assistant");
  const [signInResult] = useState(() => readSignInResult(initialQuery));

  useEffect(() => {
    // Returning from Google. Tidy the address so a reload does not repeat the message.
    if (readSignInResult(initialQuery)) window.history.replaceState(null, "", window.location.pathname);
  }, []);

  const load = useCallback(async () => {
    setState("loading");
    try {
      const result = await api.me();
      setMe(result);
      setWorkspaceId((current) => current ?? result.workspaces[0]?.id ?? null);
      setState("ready");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        setState("anonymous");
      } else {
        setError(errorMessage(caught));
        setState("error");
      }
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function logout() {
    await api.logout().catch(() => undefined);
    setMe(null);
    setWorkspaceId(null);
    setState("anonymous");
  }

  if (state === "loading") return <p className="center muted">Loading…</p>;
  if (state === "anonymous") return <Login onLoggedIn={() => void load()} />;
  if (state === "error" || !me) {
    return (
      <div className="center">
        <p role="alert" className="error">{error}</p>
        <button type="button" onClick={() => void load()}>Try again</button>
      </div>
    );
  }

  const workspace = me.workspaces.find((item) => item.id === workspaceId);

  return (
    <div className="shell">
      <header className="topbar">
        <strong className="brand">OpsAssist</strong>
        <nav aria-label="Main">
          <button type="button" className={screen === "assistant" ? "tab active" : "tab"} aria-current={screen === "assistant" ? "page" : undefined} onClick={() => setScreen("assistant")}>
            Assistant
          </button>
          <button type="button" className={screen === "knowledge" ? "tab active" : "tab"} aria-current={screen === "knowledge" ? "page" : undefined} onClick={() => setScreen("knowledge")}>
            Knowledge
          </button>
          {workspace && workspace.role !== "viewer" && (
            <button type="button" className={screen === "integrations" ? "tab active" : "tab"} aria-current={screen === "integrations" ? "page" : undefined} onClick={() => setScreen("integrations")}>
              Integrations
            </button>
          )}
        </nav>
        <div className="topbar-right">
          {me.workspaces.length > 0 && (
            <label>
              <span className="sr-only">Active workspace</span>
              <select value={workspaceId ?? ""} onChange={(event) => setWorkspaceId(event.target.value)}>
                {me.workspaces.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} ({item.role})
                  </option>
                ))}
              </select>
            </label>
          )}
          <span className="muted user-name">{me.user.display_name}</span>
          <button type="button" className="ghost" onClick={() => void logout()}>
            Sign out
          </button>
        </div>
      </header>
      <main className="content">
        {!workspace ? (
          <p className="center muted">You are not a member of any workspace. Ask an administrator to add you.</p>
        ) : (
          <>
            {/* Hidden, not removed, on other tabs: a question being answered keeps its place and its answer. */}
            <div className="screen" hidden={screen !== "assistant"}>
              <Assistant key={workspace.id} workspaceId={workspace.id} />
            </div>
            {screen === "integrations" && workspace.role !== "viewer" ? (
              <Integrations key={workspace.id} workspaceId={workspace.id} role={workspace.role} signInResult={signInResult} />
            ) : screen !== "assistant" ? (
              <Knowledge key={workspace.id} workspaceId={workspace.id} role={workspace.role} />
            ) : null}
          </>
        )}
      </main>
    </div>
  );
}
