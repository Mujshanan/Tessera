import { useEffect } from "react";
import { Layers, ShieldCheck } from "lucide-react";
import { AssuranceInspector } from "./components/AssuranceInspector";
import { CodeInspectorDrawer } from "./components/CodeInspectorDrawer";
import { ParameterSidebar } from "./components/ParameterSidebar";
import { TrussViewport3D } from "./components/TrussViewport3D";
import { WorkflowCanvas } from "./components/WorkflowCanvas";
import { useWorkplaceStore } from "./store";

export function App() {
  const workspace = useWorkplaceStore((s) => s.workspace);
  const error = useWorkplaceStore((s) => s.error);
  const fetchWorkspace = useWorkplaceStore((s) => s.fetchWorkspace);

  useEffect(() => {
    void fetchWorkspace();
  }, [fetchWorkspace]);

  const calOk = workspace?.cal_verification?.status === "VERIFICATION_PASSED";

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <Layers size={18} color="#38bdf8" />
          <span>TESSERA</span>
          <span style={{ color: "#8fa2bd", fontWeight: 500, fontSize: 12 }}>
            Structural Workplace Spike (0.1)
          </span>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {workspace && (
            <>
              <span className="pill mono">
                {workspace.project_id} · {workspace.branch}@{workspace.revision_id.slice(0, 8)}
              </span>
              {workspace.custom_model.enabled && (
                <span className="pill custom">CUSTOM_SCRIPT ACTIVE</span>
              )}
              <span className={`pill ${calOk ? "ok" : "fail"}`}>
                <ShieldCheck size={13} />
                {calOk ? "CAL PASSED" : "CAL BLOCKED"}
              </span>
            </>
          )}
          {error && <span className="pill fail">{error}</span>}
        </div>
      </header>

      <main className="workspace-grid">
        <ParameterSidebar />
        <section className="canvas-pane">
          <WorkflowCanvas />
        </section>
        <section className="right-pane">
          <TrussViewport3D />
          <AssuranceInspector />
        </section>
      </main>

      <CodeInspectorDrawer />
    </div>
  );
}

export default App;
