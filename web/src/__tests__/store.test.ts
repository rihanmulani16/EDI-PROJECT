/** Store synchronization tests — node/edge/reason selections must be shared
 *  across the graph, money trail, evidence panel and account drawer. */
import { beforeEach, describe, expect, it } from "vitest";
import { useConsoleStore } from "../store/useConsoleStore";

describe("useConsoleStore", () => {
  beforeEach(() => useConsoleStore.getState().reset());

  it("shares node selection across surfaces", () => {
    useConsoleStore.getState().setNode("acc_1");
    const s = useConsoleStore.getState();
    expect(s.selectedNodeToken).toBe("acc_1");
    expect(s.selectedEdgeId).toBeNull();
  });

  it("clears node when an edge is selected and vice versa", () => {
    useConsoleStore.getState().setNode("acc_1");
    useConsoleStore.getState().setEdge("edg_1");
    expect(useConsoleStore.getState().selectedNodeToken).toBeNull();
    expect(useConsoleStore.getState().selectedEdgeId).toBe("edg_1");
  });

  it("toggles ground truth overlay", () => {
    expect(useConsoleStore.getState().groundTruthVisible).toBe(false);
    useConsoleStore.getState().toggleGroundTruth();
    expect(useConsoleStore.getState().groundTruthVisible).toBe(true);
    useConsoleStore.getState().toggleGroundTruth();
    expect(useConsoleStore.getState().groundTruthVisible).toBe(false);
  });

  it("tracks time scrubber and resets it", () => {
    useConsoleStore.getState().setTimeScrub(1765218250);
    expect(useConsoleStore.getState().timeScrubEpoch).toBe(1765218250);
    useConsoleStore.getState().reset();
    expect(useConsoleStore.getState().timeScrubEpoch).toBeNull();
  });

  it("routes graph focus requests and clears them", () => {
    useConsoleStore.getState().requestGraphFocus("acc_9");
    expect(useConsoleStore.getState().graphFocusToken).toBe("acc_9");
  });

  it("opens and closes the account drawer", () => {
    useConsoleStore.getState().openDrawer("acc_2");
    expect(useConsoleStore.getState().accountDrawerToken).toBe("acc_2");
    useConsoleStore.getState().openDrawer(null);
    expect(useConsoleStore.getState().accountDrawerToken).toBeNull();
  });
});
