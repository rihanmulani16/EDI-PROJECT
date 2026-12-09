/** Synchronized console state shared across graph, money trail, tables and drawers. */
import { create } from "zustand";

export interface ConsoleState {
  selectedNodeToken: string | null;
  selectedEdgeId: string | null;
  highlightedReasonId: string | null;
  lensBank: string | null;
  timeScrubEpoch: number | null;
  groundTruthVisible: boolean;
  accountDrawerToken: string | null;
  graphFocusToken: string | null;
  setNode: (token: string | null) => void;
  setEdge: (edgeId: string | null) => void;
  setReason: (reasonId: string | null) => void;
  setLensBank: (bank: string | null) => void;
  setTimeScrub: (epoch: number | null) => void;
  toggleGroundTruth: () => void;
  openDrawer: (token: string | null) => void;
  requestGraphFocus: (token: string | null) => void;
  reset: () => void;
}

export const useConsoleStore = create<ConsoleState>((set) => ({
  selectedNodeToken: null,
  selectedEdgeId: null,
  highlightedReasonId: null,
  lensBank: null,
  timeScrubEpoch: null,
  groundTruthVisible: false,
  accountDrawerToken: null,
  graphFocusToken: null,
  setNode: (token) => set({ selectedNodeToken: token, selectedEdgeId: null }),
  setEdge: (edgeId) => set({ selectedEdgeId: edgeId, selectedNodeToken: null }),
  setReason: (reasonId) => set({ highlightedReasonId: reasonId }),
  setLensBank: (bank) => set({ lensBank: bank }),
  setTimeScrub: (epoch) => set({ timeScrubEpoch: epoch }),
  toggleGroundTruth: () => set((s) => ({ groundTruthVisible: !s.groundTruthVisible })),
  openDrawer: (token) => set({ accountDrawerToken: token }),
  requestGraphFocus: (token) => set({ graphFocusToken: token }),
  reset: () =>
    set({
      selectedNodeToken: null,
      selectedEdgeId: null,
      highlightedReasonId: null,
      timeScrubEpoch: null,
      groundTruthVisible: false,
      accountDrawerToken: null,
      graphFocusToken: null,
    }),
}));
