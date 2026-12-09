import "@testing-library/jest-dom";
import { afterAll, afterEach, beforeAll, vi } from "vitest";
import { server } from "./server";
import { resetMockState } from "./handlers";

// jsdom lacks matchMedia / ResizeObserver used by charts
if (!window.matchMedia) {
  window.matchMedia = ((query: string) => ({
    matches: false,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    onchange: null,
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia;
}
if (!(window as any).ResizeObserver) {
  (window as any).ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}
if (!(window as any).EventSource) {
  (window as any).EventSource = class {
    addEventListener() {}
    removeEventListener() {}
    close() {}
    onerror: ((e: unknown) => void) | null = null;
  };
}
// SVG getBBox is missing in jsdom — d3 measures labels with it
(SVGElement.prototype as any).getBBox = () => ({ x: 0, y: 0, width: 40, height: 12 });

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  resetMockState();
});
afterAll(() => server.close());
