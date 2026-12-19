import "@testing-library/jest-dom/vitest";

/**
 * jsdom does not implement the Pointer Events API, so Testing Library falls back
 * to a plain `Event` and silently drops `clientX`, `clientY` and `button`. The
 * venue canvas drives every drag from those fields, so define a minimal
 * PointerEvent (and the capture methods jsdom also lacks) before any test runs.
 */
if (typeof window !== "undefined" && typeof window.PointerEvent === "undefined") {
  class TestPointerEvent extends MouseEvent {
    pointerId: number;
    pointerType: string;
    isPrimary: boolean;

    constructor(type: string, init: PointerEventInit = {}) {
      super(type, init);
      this.pointerId = init.pointerId ?? 1;
      this.pointerType = init.pointerType ?? "mouse";
      this.isPrimary = init.isPrimary ?? true;
    }
  }
  window.PointerEvent = TestPointerEvent as unknown as typeof PointerEvent;
}

if (typeof Element !== "undefined" && !Element.prototype.setPointerCapture) {
  Element.prototype.setPointerCapture = () => {};
  Element.prototype.releasePointerCapture = () => {};
  Element.prototype.hasPointerCapture = () => false;
}
