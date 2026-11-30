import copy
from typing import Any, List, Tuple

class UndoStack:
    def __init__(self, max_history: int = 99):
        self._undo_stack: List[Tuple[str, Any]] = []
        self._redo_stack: List[Tuple[str, Any]] = []
        self._max_history = max_history

    def push_state(self, action_name: str, state_snapshot: Any) -> None:
        self._undo_stack.append((action_name, copy.deepcopy(state_snapshot)))
        if len(self._undo_stack) > self._max_history:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def can_undo(self) -> bool:
        return len(self._undo_stack) > 0

    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0

    def undo(self, current_state: Any) -> Tuple[str, Any]:
        if not self.can_undo():
            return "", current_state
        action_name, prev_state = self._undo_stack.pop()
        self._redo_stack.append((action_name, copy.deepcopy(current_state)))
        return action_name, copy.deepcopy(prev_state)

    def redo(self, current_state: Any) -> Tuple[str, Any]:
        if not self.can_redo():
            return "", current_state
        action_name, next_state = self._redo_stack.pop()
        self._undo_stack.append((action_name, copy.deepcopy(current_state)))
        return action_name, copy.deepcopy(next_state)

