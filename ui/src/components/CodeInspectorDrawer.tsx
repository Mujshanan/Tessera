import CodeMirror from "@uiw/react-codemirror";
import { python } from "@codemirror/lang-python";
import { oneDark } from "@codemirror/theme-one-dark";
import { GitFork, Play, RotateCcw, X } from "lucide-react";
import { useWorkplaceStore } from "../store";

export function CodeInspectorDrawer() {
  const activeCodeNode = useWorkplaceStore((s) => s.activeCodeNode);
  const codeDraft = useWorkplaceStore((s) => s.codeDraft);
  const running = useWorkplaceStore((s) => s.running);
  const closeNodeCode = useWorkplaceStore((s) => s.closeNodeCode);
  const setCodeDraft = useWorkplaceStore((s) => s.setCodeDraft);
  const runUpdate = useWorkplaceStore((s) => s.runUpdate);
  const forkModelNode = useWorkplaceStore((s) => s.forkModelNode);
  const resetModelNode = useWorkplaceStore((s) => s.resetModelNode);

  if (!activeCodeNode) return null;

  const isEditable = activeCodeNode.editable;

  return (
    <div className="code-drawer">
      <div className="code-drawer-header">
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <strong>{activeCodeNode.label}</strong>
            <span className={`pill ${isEditable ? "custom" : "ok"}`}>
              {activeCodeNode.provenance}
            </span>
          </div>
          <div className="mono" style={{ fontSize: 11, color: "#8fa2bd", marginTop: 3 }}>
            {activeCodeNode.file_path}:{activeCodeNode.start_line} · {activeCodeNode.symbol} · sha:
            {activeCodeNode.code_sha256.slice(0, 12)}
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {activeCodeNode.forkable && (
            <button
              className="btn custom"
              disabled={running}
              onClick={() => void forkModelNode()}
            >
              <GitFork size={14} /> Fork to Custom Script
            </button>
          )}
          {isEditable && (
            <>
              <button
                className="btn"
                disabled={running}
                onClick={() => void resetModelNode()}
              >
                <RotateCcw size={14} /> Reset to Core
              </button>
              <button
                className="btn primary"
                disabled={running}
                onClick={() =>
                  void runUpdate({
                    custom_enabled: true,
                    custom_code: codeDraft,
                    message: "Update custom MODEL Python node",
                  })
                }
              >
                <Play size={14} /> {running ? "Running..." : "Commit & Run"}
              </button>
            </>
          )}
          <button className="btn" onClick={closeNodeCode} title="Close">
            <X size={14} />
          </button>
        </div>
      </div>

      <div className="code-drawer-body">
        <CodeMirror
          value={codeDraft}
          height="100%"
          theme={oneDark}
          extensions={[python()]}
          editable={isEditable}
          readOnly={!isEditable}
          onChange={(val) => setCodeDraft(val)}
        />
      </div>

      <div className="code-drawer-footer">
        {!isEditable ? (
          <span style={{ color: "#94a3b8" }}>
            Read-only audit of verified Tessera Python implementation.{" "}
            {activeCodeNode.forkable
              ? 'Click "Fork to Custom Script" to edit parametric geometry in an isolated sandbox.'
              : "Core solver/assurance nodes remain read-only to preserve verification integrity."}
          </span>
        ) : (
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
              <strong>Sandboxed Execution Output</strong>
              {activeCodeNode.duration_ms != null && (
                <span className="mono" style={{ color: "#7dd3fc" }}>
                  {activeCodeNode.duration_ms} ms
                </span>
              )}
            </div>
            {activeCodeNode.error ? (
              <pre className="mono" style={{ margin: 0, color: "#fca5a5", whiteSpace: "pre-wrap" }}>
                {activeCodeNode.error}
              </pre>
            ) : (
              <pre className="mono" style={{ margin: 0, color: "#cbd5e1", whiteSpace: "pre-wrap" }}>
                {activeCodeNode.stdout?.trim() || "(no stdout — build_model(inputs) succeeded)"}
              </pre>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
