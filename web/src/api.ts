/** Typed API client. Mirrors backend/src/opsassist/api/schemas.py. */

export type Role = "owner" | "admin" | "member" | "viewer";
export type Visibility = "workspace" | "restricted";
export type GroundingStatus =
  | "grounded"
  | "partially_grounded"
  | "unsupported"
  | "extractive"
  | "no_evidence"
  | "model_unavailable"
  | "budget_exceeded"
  | "withheld";

export interface User {
  id: string;
  email: string;
  display_name: string;
}
export interface Workspace {
  id: string;
  name: string;
  slug: string;
  role: Role;
}
export interface Me {
  user: User;
  workspaces: Workspace[];
}
export interface Source {
  id: string;
  name: string;
  description: string;
  visibility: Visibility;
  document_count: number;
  can_read: boolean;
}
export interface DocumentInfo {
  id: string;
  source_id: string;
  title: string;
  content_type: string;
  updated_at: string;
  current_version_number: number | null;
  latest_version_number: number;
  latest_status: "pending" | "processing" | "ready" | "failed";
  latest_error: string | null;
  chunk_count: number;
  indexed_at: string | null;
}
export interface Citation {
  marker: string;
  kind: "document" | "tool";
  chunk_id: string | null;
  document_id: string | null;
  source_id: string | null;
  tool_id: string | null;
  invocation_id: string | null;
  fetched_at: string | null;
  arguments: Record<string, unknown> | null;
  truncated: boolean;
  document_title: string | null;
  source_name: string | null;
  version_number: number | null;
  excerpt: string | null;
  section_path: string[];
  page: number | null;
  line_start: number | null;
  line_end: number | null;
  indexed_at: string | null;
  stale: boolean;
  used: boolean;
  access_revoked: boolean;
}
export interface ToolCall {
  tool_id: string;
  arguments: Record<string, unknown>;
  status: string;
  code: string | null;
  invocation_id: string | null;
  fetched_at: string | null;
}
export interface Grounding {
  planner: "not_run" | "ran" | "failed";
  search_query: string | null;
  tool_calls: ToolCall[];
  status: GroundingStatus;
  provider: string | null;
  model: string | null;
  dense_available: boolean;
  uncited_sentences: number;
  removed_citations: string[];
  stale_sources: number;
  notes: string[];
}
export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  grounding: Grounding | null;
  created_at: string;
}
export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
}
export interface Chunk {
  id: string;
  document_title: string;
  source_name: string;
  version_number: number;
  content: string;
  section_path: string[];
  page: number | null;
  line_start: number | null;
  line_end: number | null;
}

/** Status of the caller's own Google connection, for one product. */
export type GoogleProductKey = "gmail" | "calendar";

export interface GoogleStatus {
  configured: boolean;
  connected: boolean;
  connection_id: string | null;
  address: string | null;
  health: string | null;
  last_error_code: string | null;
  last_verified_at: string | null;
}
export interface Connection {
  id: string;
  provider: string;
  name: string;
  config: Record<string, unknown>;
  last_verified_at: string | null;
  created_at: string;
}
export interface ToolServer {
  id: string;
  slug: string;
  name: string;
  kind: string;
  connection_id: string | null;
  enabled: boolean;
  health: string;
  last_error_code: string | null;
  last_checked_at: string | null;
  last_discovered_at: string | null;
}
export interface Discovery {
  added: string[];
  changed: string[];
  removed: string[];
  unchanged: string[];
  rejected: { name?: string; reason?: string }[];
}
export interface NewGitHubConnection {
  slug: string;
  name: string;
  app_id: string;
  installation_id: number;
  private_key: string;
  repositories: string[];
}
export interface ToolAdmin {
  id: string;
  server_id: string;
  tool_id: string;
  name: string;
  description: string;
  review_status: "pending" | "approved" | "changed";
  enabled: boolean;
  available: boolean;
  access: "read" | "write";
  risk_level: number;
  definition_hash: string;
  pending_hash: string | null;
  /** Provider-declared and unreviewed. Shown as plain text only. */
  annotations?: Record<string, unknown>;
  pending_definition?: { annotations?: Record<string, unknown>; description?: unknown } | null;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly requestId: string | null,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, { credentials: "same-origin", ...init });
  } catch {
    throw new ApiError(0, "network_error", "The server could not be reached.", null);
  }
  if (response.status === 204) return undefined as T;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const error = (body as { error?: { code?: string; message?: string; request_id?: string } } | null)?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "unknown_error",
      error?.message ?? `Request failed with status ${response.status}.`,
      error?.request_id ?? null,
    );
  }
  return body as T;
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export const api = {
  me: () => request<Me>("/me"),
  login: (email: string, password: string) => request<User>("/auth/login", json("POST", { email, password })),
  logout: () => request<void>("/auth/logout", { method: "POST" }),

  listSources: (ws: string) => request<Source[]>(`/workspaces/${ws}/sources`),
  createSource: (ws: string, name: string, visibility: Visibility) =>
    request<Source>(`/workspaces/${ws}/sources`, json("POST", { name, visibility })),
  deleteSource: (ws: string, id: string) => request<void>(`/workspaces/${ws}/sources/${id}`, { method: "DELETE" }),

  listDocuments: (ws: string, source: string) => request<DocumentInfo[]>(`/workspaces/${ws}/sources/${source}/documents`),
  uploadDocument: (ws: string, source: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ document: DocumentInfo; deduplicated: boolean }>(`/workspaces/${ws}/sources/${source}/documents`, {
      method: "POST",
      body: form,
    });
  },
  deleteDocument: (ws: string, id: string) => request<void>(`/workspaces/${ws}/documents/${id}`, { method: "DELETE" }),
  getChunk: (ws: string, id: string) => request<Chunk>(`/workspaces/${ws}/chunks/${id}`),

  listConversations: (ws: string) => request<Conversation[]>(`/workspaces/${ws}/conversations`),
  createConversation: (ws: string, title: string) => request<Conversation>(`/workspaces/${ws}/conversations`, json("POST", { title })),
  listMessages: (ws: string, id: string) => request<Message[]>(`/workspaces/${ws}/conversations/${id}/messages`),
  ask: (ws: string, id: string, question: string) =>
    request<{ user_message: Message; answer: Message }>(`/workspaces/${ws}/conversations/${id}/messages`, json("POST", { question })),

  googleStatus: (ws: string, product: GoogleProductKey) => request<GoogleStatus>(`/workspaces/${ws}/connections/${product}`),
  authorizeGoogle: (ws: string, product: GoogleProductKey) =>
    request<{ authorization_url: string }>(`/workspaces/${ws}/connections/${product}/authorize`, { method: "POST" }),
  verifyGoogle: (ws: string, product: GoogleProductKey) =>
    request<{ verified: boolean; code: string | null }>(`/workspaces/${ws}/connections/${product}/verify`, { method: "POST" }),
  disconnectGoogle: (ws: string, product: GoogleProductKey, force: boolean) =>
    request<{ revoked_at_provider: boolean }>(`/workspaces/${ws}/connections/${product}${force ? "?force=true" : ""}`, { method: "DELETE" }),
  listConnections: (ws: string) => request<Connection[]>(`/workspaces/${ws}/connections`),
  createGitHub: (ws: string, body: NewGitHubConnection) =>
    request<{ connection: Connection; tool_server: ToolServer }>(`/workspaces/${ws}/connections/github`, json("POST", body)),
  verifyConnection: (ws: string, id: string) =>
    request<{ verified: boolean; code: string | null }>(`/workspaces/${ws}/connections/${id}/verify`, { method: "POST" }),
  setRepositories: (ws: string, id: string, repositories: string[]) =>
    request<Connection>(`/workspaces/${ws}/connections/${id}/repositories`, json("PUT", { repositories })),
  replaceKey: (ws: string, id: string, privateKey: string) =>
    request<Connection>(`/workspaces/${ws}/connections/${id}/key`, json("PUT", { private_key: privateKey })),
  deleteConnection: (ws: string, id: string) => request<void>(`/workspaces/${ws}/connections/${id}`, { method: "DELETE" }),
  listToolServers: (ws: string) => request<ToolServer[]>(`/workspaces/${ws}/tool-servers`),
  discoverTools: (ws: string, serverId: string) => request<Discovery>(`/workspaces/${ws}/tool-servers/${serverId}/discover`, { method: "POST" }),
  listTools: (ws: string) => request<ToolAdmin[]>(`/workspaces/${ws}/tools`),
  approveReadTool: (ws: string, tool: ToolAdmin) =>
    request<ToolAdmin>(
      `/workspaces/${ws}/tools/${tool.id}/review`,
      json("POST", { definition_hash: tool.pending_hash ?? tool.definition_hash, risk_level: 0, access: "read", enabled: true }),
    ),
};

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.requestId ? `${error.message} (reference ${error.requestId})` : error.message;
  }
  return "Something went wrong.";
}
