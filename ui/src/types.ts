export interface StructureParams {
  span_m: number;
  rise_m: number;
  area_m2: number;
  elastic_modulus_pa: number;
  steel_density_kg_m3: number;
}

export interface LoadCaseParams {
  load_N: number;
  load_node: number;
  direction: string;
}

export interface WorkflowNodeDTO {
  id: string;
  label: string;
  subtitle: string;
  category: string;
  position: { x: number; y: number };
  state: string;
  ledger_state: string;
  provenance: "CORE_VERIFIED" | "CUSTOM_SCRIPT";
  forkable: boolean;
  error: string | null;
  summary: string;
}

export interface WorkflowEdgeDTO {
  id: string;
  source: string;
  target: string;
}

export interface SceneNode {
  id: number;
  x: number;
  y: number;
  z: number;
  dx: number;
  dy: number;
  dz: number;
  support: [number, number];
  reaction: [number, number];
  is_loaded: boolean;
  load_N: number;
}

export interface SceneMember {
  id: number;
  i: number;
  j: number;
  role: string;
  area_m2: number;
  axial_force_N: number;
  stress_MPa: number;
  length_m: number | null;
  mass_kg: number | null;
}

export interface ScenePayload {
  nodes: SceneNode[];
  members: SceneMember[];
  max_displacement_m: number;
  max_abs_force_N: number;
}

export interface NodeSourcePayload {
  node_id: string;
  label: string;
  provenance: "CORE_VERIFIED" | "CUSTOM_SCRIPT";
  editable: boolean;
  forkable: boolean;
  module: string;
  symbol: string;
  file_path: string;
  start_line: number;
  source: string;
  code_sha256: string;
  stdout?: string;
  duration_ms?: number | null;
  error?: string | null;
}

export interface RevisionEntry {
  revision_id: string;
  parent_revision_id: string | null;
  snapshot_fingerprint: string;
  created_at: string;
  author: string;
  message: string;
}

export interface DiffChange {
  object_id: string;
  path: string;
  kind: string;
  before?: unknown;
  after?: unknown;
}

export interface WorkspaceStatePayload {
  project_id: string;
  branch: string;
  revision_id: string;
  parent_revision_id: string | null;
  snapshot_fingerprint: string;
  parameters: {
    structure: StructureParams;
    load_case: LoadCaseParams;
  };
  custom_model: {
    enabled: boolean;
    code: string;
    code_sha256: string;
    stdout: string;
    duration_ms: number | null;
    error: string | null;
  };
  nodes: WorkflowNodeDTO[];
  edges: WorkflowEdgeDTO[];
  scene: ScenePayload | null;
  cal_verification: {
    status: string;
    method: string;
    max_errors: Record<string, number>;
    tolerances: Record<string, number>;
  } | null;
  report: {
    execution_id: string;
    computation_status: string;
    verification_status: string;
    evidence_status: string;
    approval_status: string;
    release_status: string;
    quantity_summary: {
      total_gross_volume_m3: number;
      total_steel_mass_kg: number;
    };
    evidence_sha256: string;
  } | null;
  failure_details: Record<string, string>;
  call_counts: Record<string, number>;
  revisions: RevisionEntry[];
  diff_from_parent: DiffChange[];
}
