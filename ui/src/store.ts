import { create } from "zustand";
import type { NodeSourcePayload, StructureParams, WorkspaceStatePayload } from "./types";

interface WorkplaceStore {
  workspace: WorkspaceStatePayload | null;
  loading: boolean;
  running: boolean;
  error: string | null;
  selectedMemberId: number | null;
  deformScale: number;
  showDeformed: boolean;
  activeCodeNode: NodeSourcePayload | null;
  codeDraft: string;
  codeLoading: boolean;

  fetchWorkspace: () => Promise<void>;
  runUpdate: (payload: {
    structure?: Partial<StructureParams>;
    load_N?: number;
    custom_enabled?: boolean;
    custom_code?: string;
    message?: string;
  }) => Promise<void>;
  openNodeCode: (nodeId: string) => Promise<void>;
  closeNodeCode: () => void;
  setCodeDraft: (code: string) => void;
  forkModelNode: () => Promise<void>;
  resetModelNode: () => Promise<void>;
  setSelectedMemberId: (id: number | null) => void;
  setDeformScale: (scale: number) => void;
  setShowDeformed: (show: boolean) => void;
}

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const useWorkplaceStore = create<WorkplaceStore>((set, get) => ({
  workspace: null,
  loading: false,
  running: false,
  error: null,
  selectedMemberId: null,
  deformScale: 120,
  showDeformed: true,
  activeCodeNode: null,
  codeDraft: "",
  codeLoading: false,

  fetchWorkspace: async () => {
    set({ loading: true, error: null });
    try {
      const workspace = await apiJson<WorkspaceStatePayload>("/api/workspace");
      set({ workspace, loading: false });
    } catch (err) {
      set({ error: (err as Error).message, loading: false });
    }
  },

  runUpdate: async (payload) => {
    set({ running: true, error: null });
    try {
      const workspace = await apiJson<WorkspaceStatePayload>("/api/workspace/run", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      set({ workspace, running: false });
      const active = get().activeCodeNode;
      if (active) {
        const refreshed = await apiJson<NodeSourcePayload>(`/api/nodes/${active.node_id}/source`);
        set({ activeCodeNode: refreshed, codeDraft: refreshed.source });
      }
    } catch (err) {
      set({ error: (err as Error).message, running: false });
    }
  },

  openNodeCode: async (nodeId) => {
    set({ codeLoading: true, error: null });
    try {
      const source = await apiJson<NodeSourcePayload>(`/api/nodes/${nodeId}/source`);
      set({
        activeCodeNode: source,
        codeDraft: source.source,
        codeLoading: false,
      });
    } catch (err) {
      set({ error: (err as Error).message, codeLoading: false });
    }
  },

  closeNodeCode: () => set({ activeCodeNode: null, codeDraft: "" }),

  setCodeDraft: (codeDraft) => set({ codeDraft }),

  forkModelNode: async () => {
    set({ running: true, error: null });
    try {
      const workspace = await apiJson<WorkspaceStatePayload>("/api/nodes/MODEL/fork", {
        method: "POST",
      });
      const source = await apiJson<NodeSourcePayload>("/api/nodes/MODEL/source");
      set({
        workspace,
        activeCodeNode: source,
        codeDraft: source.source,
        running: false,
      });
    } catch (err) {
      set({ error: (err as Error).message, running: false });
    }
  },

  resetModelNode: async () => {
    set({ running: true, error: null });
    try {
      const workspace = await apiJson<WorkspaceStatePayload>("/api/nodes/MODEL/reset", {
        method: "POST",
      });
      const source = await apiJson<NodeSourcePayload>("/api/nodes/MODEL/source");
      set({
        workspace,
        activeCodeNode: source,
        codeDraft: source.source,
        running: false,
      });
    } catch (err) {
      set({ error: (err as Error).message, running: false });
    }
  },

  setSelectedMemberId: (selectedMemberId) => set({ selectedMemberId }),
  setDeformScale: (deformScale) => set({ deformScale }),
  setShowDeformed: (showDeformed) => set({ showDeformed }),
}));
