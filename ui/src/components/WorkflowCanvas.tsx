import { useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  Handle,
  MiniMap,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Code2, Lock, Sparkles } from "lucide-react";
import { useWorkplaceStore } from "../store";
import type { WorkflowNodeDTO } from "../types";

type TesseraNodeData = WorkflowNodeDTO & Record<string, unknown>;

function StructureInputSliders() {
  const structure = useWorkplaceStore((s) => s.workspace?.parameters.structure);
  const running = useWorkplaceStore((s) => s.running);
  const runUpdate = useWorkplaceStore((s) => s.runUpdate);

  const [spanM, setSpanM] = useState(4.0);
  const [riseM, setRiseM] = useState(3.0);
  const [areaCm2, setAreaCm2] = useState(10.0);
  const [eGpa, setEGpa] = useState(200.0);

  useEffect(() => {
    if (!structure) return;
    setSpanM(structure.span_m);
    setRiseM(structure.rise_m);
    setAreaCm2(Number((structure.area_m2 * 10_000).toFixed(2)));
    setEGpa(Number((structure.elastic_modulus_pa / 1e9).toFixed(1)));
  }, [structure]);

  const commit = (next: { span_m?: number; rise_m?: number; area_m2?: number; elastic_modulus_pa?: number }, msg: string) => {
    void runUpdate({
      structure: {
        span_m: next.span_m ?? spanM,
        rise_m: next.rise_m ?? riseM,
        area_m2: next.area_m2 ?? areaCm2 / 10_000,
        elastic_modulus_pa: next.elastic_modulus_pa ?? eGpa * 1e9,
      },
      message: msg,
    });
  };

  return (
    <div
      className="nodrag nopan nowheel node-sliders"
      onDoubleClick={(e) => e.stopPropagation()}
    >
      <div className="node-slider-row">
        <div className="node-slider-head">
          <span>Span</span>
          <span>{spanM.toFixed(2)} m</span>
        </div>
        <input
          type="range"
          min={2.0}
          max={12.0}
          step={0.25}
          disabled={running}
          value={spanM}
          onChange={(e) => setSpanM(Number(e.target.value))}
          onPointerUp={() => commit({ span_m: spanM }, `Set span = ${spanM.toFixed(2)} m`)}
        />
      </div>

      <div className="node-slider-row">
        <div className="node-slider-head">
          <span>Rise</span>
          <span>{riseM.toFixed(2)} m</span>
        </div>
        <input
          type="range"
          min={1.0}
          max={6.0}
          step={0.25}
          disabled={running}
          value={riseM}
          onChange={(e) => setRiseM(Number(e.target.value))}
          onPointerUp={() => commit({ rise_m: riseM }, `Set rise = ${riseM.toFixed(2)} m`)}
        />
      </div>

      <div className="node-slider-row">
        <div className="node-slider-head">
          <span>Area</span>
          <span>{areaCm2.toFixed(1)} cm²</span>
        </div>
        <input
          type="range"
          min={2.0}
          max={50.0}
          step={0.5}
          disabled={running}
          value={areaCm2}
          onChange={(e) => setAreaCm2(Number(e.target.value))}
          onPointerUp={() => commit({ area_m2: areaCm2 / 10_000 }, `Set area = ${areaCm2.toFixed(1)} cm²`)}
        />
      </div>

      <div className="node-slider-row">
        <div className="node-slider-head">
          <span>Modulus E</span>
          <span>{eGpa.toFixed(0)} GPa</span>
        </div>
        <input
          type="range"
          min={70}
          max={250}
          step={5}
          disabled={running}
          value={eGpa}
          onChange={(e) => setEGpa(Number(e.target.value))}
          onPointerUp={() => commit({ elastic_modulus_pa: eGpa * 1e9 }, `Set E = ${eGpa.toFixed(0)} GPa`)}
        />
      </div>
    </div>
  );
}

function LoadInputSlider() {
  const loadCase = useWorkplaceStore((s) => s.workspace?.parameters.load_case);
  const running = useWorkplaceStore((s) => s.running);
  const runUpdate = useWorkplaceStore((s) => s.runUpdate);

  const [loadKn, setLoadKn] = useState(100.0);

  useEffect(() => {
    if (!loadCase) return;
    setLoadKn(Number((loadCase.load_N / 1000).toFixed(1)));
  }, [loadCase]);

  return (
    <div
      className="nodrag nopan nowheel node-sliders"
      onDoubleClick={(e) => e.stopPropagation()}
    >
      <div className="node-slider-row">
        <div className="node-slider-head">
          <span>Apex Load (Fy ↓)</span>
          <span>{loadKn.toFixed(0)} kN</span>
        </div>
        <input
          type="range"
          min={10}
          max={500}
          step={10}
          disabled={running}
          value={loadKn}
          onChange={(e) => setLoadKn(Number(e.target.value))}
          onPointerUp={() =>
            void runUpdate({
              load_N: loadKn * 1000,
              message: `Set apex load = ${loadKn.toFixed(0)} kN`,
            })
          }
        />
      </div>
    </div>
  );
}

function TesseraNodeCard({ data }: NodeProps<Node<TesseraNodeData>>) {
  const isCustom = data.provenance === "CUSTOM_SCRIPT";
  const isInputNode = data.id === "STRUCTURE_INPUT" || data.id === "LOAD_INPUT";
  const badgeClass =
    data.state === "SUCCEEDED"
      ? "ok"
      : data.state === "FAILED"
        ? "fail"
        : "warn";

  return (
    <div className={`tessera-node ${isInputNode ? "input-node" : ""} state-${data.state}`}>
      {!isInputNode && (
        <Handle type="target" position={Position.Left} style={{ background: "#38bdf8" }} />
      )}
      <div className="tessera-node-head">
        <span className="tessera-node-title">{data.label}</span>
        <span className={`pill ${badgeClass}`} style={{ padding: "1px 6px", fontSize: 10 }}>
          {data.ledger_state}
        </span>
      </div>
      <div className="tessera-node-sub">{data.subtitle}</div>

      {data.id === "STRUCTURE_INPUT" && <StructureInputSliders />}
      {data.id === "LOAD_INPUT" && <LoadInputSlider />}

      <div className="tessera-node-summary">{data.summary}</div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginTop: 6,
          fontSize: 10,
          color: "#8fa2bd",
        }}
      >
        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
          {isCustom ? <Sparkles size={11} color="#d8b4fe" /> : <Lock size={11} color="#86efac" />}
          {data.provenance}
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 3, color: "#7dd3fc" }}>
          <Code2 size={11} /> 2× click
        </span>
      </div>
      {data.error && (
        <div style={{ marginTop: 6, color: "#fca5a5", fontSize: 10, wordBreak: "break-word" }}>
          {data.error}
        </div>
      )}
      <Handle type="source" position={Position.Right} style={{ background: "#38bdf8" }} />
    </div>
  );
}

const nodeTypes = { tesseraNode: TesseraNodeCard };

export function WorkflowCanvas() {
  const workspace = useWorkplaceStore((s) => s.workspace);
  const openNodeCode = useWorkplaceStore((s) => s.openNodeCode);

  const nodes = useMemo<Node<TesseraNodeData>[]>(() => {
    if (!workspace) return [];
    return workspace.nodes.map((n) => ({
      id: n.id,
      type: "tesseraNode",
      position: n.position,
      data: n as TesseraNodeData,
      draggable: true,
    }));
  }, [workspace]);

  const edges = useMemo<Edge[]>(() => {
    if (!workspace) return [];
    return workspace.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      animated: false,
      style: { stroke: "#3b5274", strokeWidth: 1.8 },
    }));
  }, [workspace]);

  return (
    <div style={{ width: "100%", height: "100%", position: "relative" }}>
      <div
        style={{
          position: "absolute",
          top: 10,
          left: 12,
          zIndex: 10,
          background: "rgba(17, 24, 36, 0.88)",
          border: "1px solid #243248",
          borderRadius: 6,
          padding: "5px 10px",
          fontSize: 11,
          color: "#cbd5e1",
        }}
      >
        Parametric Workflow DAG — Drag sliders inside input nodes, or <strong>double-click any node</strong> to inspect/fork Python code
      </div>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.14 }}
        onNodeDoubleClick={(_, node) => {
          void openNodeCode(node.id);
        }}
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#1d2a3d" gap={20} />
        <Controls />
        <MiniMap
          nodeColor={(n) =>
            (n.data as TesseraNodeData)?.state === "FAILED"
              ? "#ef4444"
              : (n.data as TesseraNodeData)?.provenance === "CUSTOM_SCRIPT"
                ? "#a855f7"
                : "#22c55e"
          }
          style={{ background: "#0e141f" }}
        />
      </ReactFlow>
    </div>
  );
}
