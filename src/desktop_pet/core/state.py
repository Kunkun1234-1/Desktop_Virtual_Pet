from enum import Enum
import os
from ..utils.path_utils import get_resource_path

class PetState(Enum):
    IDLE = "idle"
    WORKING = "working"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    SLEEPING = "sleeping"
    TIRED = "tired"
    FAINT = "faint"
    DIZZY = "dizzy"
    TAIL_MASTER = "tail_master"
    HAPPY = "happy"

class StateManager:
    def __init__(self):
        self._current_state = PetState.IDLE
        self._previous_state = None
        self._observers = []

    @property
    def current_state(self):
        return self._current_state

    def set_state(self, new_state: PetState):
        if self._current_state != new_state:
            self._previous_state = self._current_state
            self._current_state = new_state
            self._notify_observers()

    def add_observer(self, callback):
        self._observers.append(callback)

    def _notify_observers(self):
        for callback in self._observers:
            callback(self._current_state)

    def get_animation_for_state(self, state: PetState):
        # Return animation asset path/name based on state
        # Prefer GIF if available
        gif_path = get_resource_path(f"assets/pet_{state.value}.gif")
        if os.path.exists(gif_path):
            return gif_path
        return get_resource_path(f"assets/pet_{state.value}.png")
