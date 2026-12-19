import { useCallback, useRef, useState } from "react";

export interface Viewport {
  /** Canvas units -> screen pixels. */
  zoom: number;
  /** Screen-pixel offset of the canvas origin. */
  panX: number;
  panY: number;
}

export const MIN_ZOOM = 0.08;
export const MAX_ZOOM = 4;

const INITIAL: Viewport = { zoom: 0.5, panX: 0, panY: 0 };

export function clampZoom(zoom: number): number {
  return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom));
}

export function useViewport() {
  const [viewport, setViewport] = useState<Viewport>(INITIAL);
  const panStart = useRef<{ x: number; y: number; panX: number; panY: number } | null>(
    null
  );

  /** Convert a client (screen) point into canvas units. */
  const toCanvas = useCallback(
    (clientX: number, clientY: number, rect: DOMRect) => ({
      x: (clientX - rect.left - viewport.panX) / viewport.zoom,
      y: (clientY - rect.top - viewport.panY) / viewport.zoom,
    }),
    [viewport]
  );

  /** Zoom about a fixed screen point so the content under the cursor stays put. */
  const zoomAt = useCallback((factor: number, screenX: number, screenY: number) => {
    setViewport((prev) => {
      const next = clampZoom(prev.zoom * factor);
      if (next === prev.zoom) return prev;
      const scale = next / prev.zoom;
      return {
        zoom: next,
        panX: screenX - (screenX - prev.panX) * scale,
        panY: screenY - (screenY - prev.panY) * scale,
      };
    });
  }, []);

  const zoomBy = useCallback(
    (factor: number, rect?: DOMRect | null) => {
      const cx = rect ? rect.width / 2 : 0;
      const cy = rect ? rect.height / 2 : 0;
      zoomAt(factor, cx, cy);
    },
    [zoomAt]
  );

  const fitToScreen = useCallback(
    (venueWidth: number, venueHeight: number, rect: DOMRect | null, padding = 32) => {
      if (!rect || rect.width <= 0 || rect.height <= 0) return;
      const zoom = clampZoom(
        Math.min(
          (rect.width - padding * 2) / venueWidth,
          (rect.height - padding * 2) / venueHeight
        )
      );
      setViewport({
        zoom,
        panX: (rect.width - venueWidth * zoom) / 2,
        panY: (rect.height - venueHeight * zoom) / 2,
      });
    },
    []
  );

  /** Centre a canvas point in the viewport without changing the zoom level. */
  const centreOn = useCallback((x: number, y: number, rect: DOMRect | null) => {
    if (!rect) return;
    setViewport((prev) => ({
      ...prev,
      panX: rect.width / 2 - x * prev.zoom,
      panY: rect.height / 2 - y * prev.zoom,
    }));
  }, []);

  const beginPan = useCallback((clientX: number, clientY: number) => {
    panStart.current = {
      x: clientX,
      y: clientY,
      panX: viewport.panX,
      panY: viewport.panY,
    };
  }, [viewport.panX, viewport.panY]);

  const updatePan = useCallback((clientX: number, clientY: number) => {
    const start = panStart.current;
    if (!start) return;
    setViewport((prev) => ({
      ...prev,
      panX: start.panX + (clientX - start.x),
      panY: start.panY + (clientY - start.y),
    }));
  }, []);

  const endPan = useCallback(() => {
    panStart.current = null;
  }, []);

  const isPanning = () => panStart.current !== null;

  return {
    viewport,
    toCanvas,
    zoomAt,
    zoomBy,
    fitToScreen,
    centreOn,
    beginPan,
    updatePan,
    endPan,
    isPanning,
  };
}
