import { RotateCcw } from "lucide-react";
import { useWorkplaceStore } from "../store";

export function ParameterSidebar() {
  const workspace = useWorkplaceStore((s) => s.workspace);
  const running = useWorkplaceStore((s) => s.running);
  const runUpdate = useWorkplaceStore((s) => s.runUpdate);
  const openNodeCode = useWorkplaceStore((s) => s.openNodeCode);

  const resetDefaults = () => {
    void runUpdate({
      structure: {
        span_m: 4.0,
        rise_m: 3.0,
        area_m2: 0.001,
        elastic_modulus_pa: 200e9,
      },
      load_N: 100_000,
      message: "Reset to reference truss benchmark",
    });
  };

  const s = workspace?.parameters.structure;
  const l = workspace?.parameters.load_case;

  return (
    <aside className="sidebar">
      <div className="section-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
          <h3 className="section-title" style={{ margin: 0 }}>Active Snapshot</h3>
          <button className="btn" disabled={running} onClick={resetDefaults} title="Reset to reference defaults">
            <RotateCcw size={12} /> Reset
          </button>
        </div>

        {s && l ? (
          <div className="mono" style={{ fontSize: 11, color: "#cbd5e1", lineHeight: 1.7 }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span>span_m</span>
              <span style={{ color: "#38bdf8" }}>{s.span_m.toFixed(2)} m</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span>rise_m</span>
              <span style={{ color: "#38bdf8" }}>{s.rise_m.toFixed(2)} m</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span>area_m2</span>
              <span style={{ color: "#38bdf8" }}>{(s.area_m2 * 10_000).toFixed(1)} cm²</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span>E</span>
              <span style={{ color: "#38bdf8" }}>{(s.elastic_modulus_pa / 1e9).toFixed(0)} GPa</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span>load_N</span>
              <span style={{ color: "#fb7185" }}>{(l.load_N / 1000).toFixed(0)} kN ↓</span>
            </div>
            <div style={{ marginTop: 8, fontSize: 10, color: "#8fa2bd" }}>
              Adjust sliders directly on the <strong>Structure Parameters</strong> &{" "}
              <strong>Load Case 01</strong> nodes.
            </div>
          </div>
        ) : (
          <div style={{ fontSize: 12, color: "#8fa2bd" }}>Loading snapshot...</div>
        )}

        <button
          className="btn custom"
          style={{ width: "100%", marginTop: 10 }}
          onClick={() => void openNodeCode("MODEL")}
        >
          Inspect / Edit MODEL Python
        </button>
      </div>

      {workspace && (
        <div className="section-card">
          <h3 className="section-title">Execution Call Counts</h3>
          <div className="mono" style={{ fontSize: 11, color: "#cbd5e1", lineHeight: 1.7 }}>
            {Object.entries(workspace.call_counts).map(([k, v]) => (
              <div key={k} style={{ display: "flex", justifyContent: "space-between" }}>
                <span>{k}</span>
                <span style={{ color: v === 0 ? "#86efac" : "#7dd3fc" }}>
                  {v === 0 ? "0 (cached)" : `${v} run`}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {workspace && workspace.diff_from_parent.length > 0 && (
        <div className="section-card">
          <h3 className="section-title">Semantic Diff vs. Parent</h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 11 }}>
            {workspace.diff_from_parent.map((ch, idx) => (
              <div
                key={idx}
                className="mono"
                style={{
                  background: "#0d131d",
                  padding: "5px 7px",
                  borderRadius: 4,
                  borderLeft: "2px solid #38bdf8",
                  wordBreak: "break-word",
                }}
              >
                <div style={{ color: "#93c5fd" }}>{ch.path}</div>
                <div style={{ color: "#cbd5e1" }}>
                  {ch.kind === "modified"
                    ? `${String(ch.before).slice(0, 24)} → ${String(ch.after).slice(0, 24)}`
                    : ch.kind}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </aside>
  );
}
