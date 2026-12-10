import type { ToolAdmin } from "../api";

/**
 * Approving a changed tool accepts its pending definition, so the reviewer must read that text,
 * not the one approved earlier. Provider text is untrusted and rendered as plain text only.
 */
export function ToolDescription({ tool }: { tool: ToolAdmin }) {
  const pending = tool.pending_definition?.description;
  if (typeof pending !== "string" || pending === tool.description) {
    return <p className="source-meta">{tool.description}</p>;
  }
  return (
    <>
      <p className="source-meta">
        <strong>Changed by the provider.</strong> Approving accepts this new description:
      </p>
      <p className="source-meta">{pending}</p>
      <details>
        <summary>Previously approved description</summary>
        <p className="source-meta">{tool.description}</p>
      </details>
    </>
  );
}
