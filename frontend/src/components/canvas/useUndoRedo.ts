import { useCallback, useRef, useState } from "react";

/**
 * A single reversible editor action.
 *
 * Layout commands mutate local draft state; seat commands call the backend, so
 * both `undo` and `redo` may be asynchronous and may reject. A failed undo or
 * redo leaves the stacks untouched so the organizer can retry or fix the cause.
 */
export interface Command {
  label: string;
  undo: () => void | Promise<void>;
  redo: () => void | Promise<void>;
}

const MAX_HISTORY = 100;

export function useUndoRedo() {
  const [undoStack, setUndoStack] = useState<Command[]>([]);
  const [redoStack, setRedoStack] = useState<Command[]>([]);
  const busy = useRef(false);

  const push = useCallback((command: Command) => {
    setUndoStack((prev) => [...prev, command].slice(-MAX_HISTORY));
    setRedoStack([]);
  }, []);

  const clear = useCallback(() => {
    setUndoStack([]);
    setRedoStack([]);
  }, []);

  const undo = useCallback(async () => {
    if (busy.current) return;
    const command = undoStack[undoStack.length - 1];
    if (!command) return;
    busy.current = true;
    try {
      await command.undo();
      setUndoStack((prev) => prev.slice(0, -1));
      setRedoStack((prev) => [...prev, command]);
    } finally {
      busy.current = false;
    }
  }, [undoStack]);

  const redo = useCallback(async () => {
    if (busy.current) return;
    const command = redoStack[redoStack.length - 1];
    if (!command) return;
    busy.current = true;
    try {
      await command.redo();
      setRedoStack((prev) => prev.slice(0, -1));
      setUndoStack((prev) => [...prev, command].slice(-MAX_HISTORY));
    } finally {
      busy.current = false;
    }
  }, [redoStack]);

  return {
    push,
    clear,
    undo,
    redo,
    canUndo: undoStack.length > 0,
    canRedo: redoStack.length > 0,
    nextUndoLabel: undoStack[undoStack.length - 1]?.label ?? null,
    nextRedoLabel: redoStack[redoStack.length - 1]?.label ?? null,
  };
}
