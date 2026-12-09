/** Narrative + money trail rendering. */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import MoneyTrail from "../components/MoneyTrail";
import NarrativePanel from "../components/NarrativePanel";
import { ringDetailA } from "../mocks/fixtures";
import { useConsoleStore } from "../store/useConsoleStore";

describe("NarrativePanel", () => {
  it("shows every sentence with its citation chips and the attribution label", () => {
    render(<NarrativePanel narrative={ringDetailA.narrative} reasons={ringDetailA.reasons} />);
    expect(screen.getByTestId("narrative-body")).toHaveTextContent(/median dwell time of 11 minutes/i);
    expect(screen.getByTestId("narrative-validity")).toHaveTextContent(/validated against evidence/i);
    expect(screen.getByTestId("narrative-attribution")).toHaveTextContent(/FraudMesh template narrator/);
    // every sentence carried at least one cite in the fixture
    ringDetailA.narrative.sentences.forEach((s) => {
      expect(s.cites.length).toBeGreaterThan(0);
    });
  });

  it("marks missing citations as unverified", () => {
    const broken = {
      ...ringDetailA.narrative,
      sentences: [{ sentence: "Something about 42 accounts.", cites: ["evd_missing"] }],
    };
    render(<NarrativePanel narrative={broken} reasons={ringDetailA.reasons} />);
    expect(screen.getByTitle(/missing evidence evd_missing/i)).toHaveTextContent("unverified");
  });
});

describe("MoneyTrail", () => {
  it("renders one arc per visible transaction and labels amounts", () => {
    const { container } = render(
      <MoneyTrail members={ringDetailA.members} edges={ringDetailA.edges} width={800} height={300} />,
    );
    const paths = container.querySelectorAll("path.flow");
    expect(paths.length).toBe(5);
    expect(container.querySelector("svg")?.getAttribute("aria-label")).toMatch(/money trail/i);
  });

  it("slices the trail with the time scrubber", () => {
    useConsoleStore.getState().reset();
    useConsoleStore.getState().setTimeScrub(1765218250); // right after the first hop
    const { container } = render(
      <MoneyTrail members={ringDetailA.members} edges={ringDetailA.edges} width={800} height={300} />,
    );
    expect(container.querySelectorAll("path.flow").length).toBe(1);
    useConsoleStore.getState().reset();
  });
});
