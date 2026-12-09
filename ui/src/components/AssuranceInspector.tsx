import { useWorkplaceStore } from "../store";

export function AssuranceInspector() {
  const workspace = useWorkplaceStore((s) => s.workspace);
  const selectedMemberId = useWorkplaceStore((s) => s.selectedMemberId);
  const setSelectedMemberId = useWorkplaceStore((s) => s.setSelectedMemberId);

  if (!workspace) {
    return <div style={{ padding: 14, color: "#8fa2bd" }}>Loading workspace...</div>;
  }

  const cal = workspace.cal_verification;
  const report = workspace.report;
  const members = workspace.scene?.members ?? [];

  return (
    <div style={{ padding: 12, overflowY: "auto", display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="section-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
          <h3 className="section-title" style={{ margin: 0 }}>CAL Verification & Evidence</h3>
          <span className={`pill ${cal?.status === "VERIFICATION_PASSED" ? "ok" : "fail"}`}>
            {cal?.status ?? "BLOCKED"}
          </span>
        </div>

        {cal ? (
          <div className="mono" style={{ fontSize: 11, color: "#cbd5e1", lineHeight: 1.65 }}>
            <div>max Δu: {cal.max_errors.displacement_m.toExponential(2)} m</div>
            <div>max ΔR: {cal.max_errors.reaction_N.toExponential(2)} N</div>
            <div>max ΔN: {cal.max_errors.axial_force_N.toExponential(2)} N</div>
          </div>
        ) : (
          <div style={{ fontSize: 12, color: "#fca5a5" }}>
            Downstream verification blocked until upstream failure is resolved.
          </div>
        )}

        {report && (
          <div
            className="mono"
            style={{
              marginTop: 8,
              paddingTop: 8,
              borderTop: "1px solid #243248",
              fontSize: 11,
              color: "#94a3b8",
              lineHeight: 1.6,
            }}
          >
            <div>
              Mass: <strong style={{ color: "#e2e8f0" }}>{report.quantity_summary.total_steel_mass_kg.toFixed(2)} kg</strong> ·
              Vol: {report.quantity_summary.total_gross_volume_m3.toFixed(5)} m³
            </div>
            <div>Approval: <strong style={{ color: "#fcd34d" }}>{report.approval_status}</strong></div>
            <div>Evidence: sha:{report.evidence_sha256.slice(0, 14)}</div>
          </div>
        )}
      </div>

      <div className="section-card">
        <h3 className="section-title">Member Forces & Stresses</h3>
        <table className="table-mini mono">
          <thead>
            <tr>
              <th>ID</th>
              <th>Role</th>
              <th>Axial (kN)</th>
              <th>σ (MPa)</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => {
              const selected = selectedMemberId === m.id;
              return (
                <tr
                  key={m.id}
                  onClick={() => setSelectedMemberId(selected ? null : m.id)}
                  style={{
                    cursor: "pointer",
                    background: selected ? "rgba(56, 189, 248, 0.16)" : "transparent",
                  }}
                >
                  <td>#{m.id}</td>
                  <td>{m.role}</td>
                  <td style={{ color: m.axial_force_N >= 0 ? "#7dd3fc" : "#fda4af" }}>
                    {(m.axial_force_N / 1000).toFixed(2)}
                  </td>
                  <td>{m.stress_MPa.toFixed(2)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="section-card">
        <h3 className="section-title">SQLite Revision History</h3>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {workspace.revisions.slice(0, 6).map((rev) => {
            const isHead = rev.revision_id === workspace.revision_id;
            return (
              <div
                key={rev.revision_id}
                style={{
                  fontSize: 11,
                  padding: "5px 7px",
                  borderRadius: 4,
                  background: isHead ? "rgba(56, 189, 248, 0.12)" : "#0d131d",
                  border: `1px solid ${isHead ? "rgba(56, 189, 248, 0.45)" : "#1e293b"}`,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <strong className="mono">{rev.revision_id.slice(0, 8)}</strong>
                  <span style={{ color: "#8fa2bd" }}>{rev.author}</span>
                </div>
                <div style={{ color: "#cbd5e1", marginTop: 2 }}>{rev.message}</div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
