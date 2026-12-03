from dataclasses import dataclass
from enum import Enum, IntEnum, auto
from types import TracebackType
from typing import Callable, Any

State = Enum


@dataclass(frozen=True)
class StateHooks:
    """Function hooks for states.

    Attributes:
        entry: State entry function or None
        run: State run function. This must be defined.
        exit: State exit function or None
    """
    entry: Callable[[], None] | None
    run: Callable[[], None]
    exit: Callable[[], None] | None


class StateAction(IntEnum):
    """State action enumerations for instrumentation purposes.

    Attributes:
        STATE_ACTION_ENTRY: Entry function is about to run.
        STATE_ACTION_RUNl Run function is about to run.
        STATE_ACTION_EXIT: Exit function is about to run.
    """
    STATE_ACTION_ENTRY = auto()
    STATE_ACTION_RUN = auto()
    STATE_ACTION_EXIT = auto()


@dataclass(frozen=True)
class StateMachineInstrumentationHooks:
    """State machine instrumentation hooks.

    Attributes:
        transition_hook: Callback that gets called whenever a state transition occurs.
        action_hook: Callback that gets called before a state action occurs.
    """
    transition_hook: Callable[[State | None, State], None]
    action_hook: Callable[[State, StateAction], None]


class _StateMachineContextManager:
    _state = False

    def __enter__(self):
        self._state = True

    def __exit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None,
                 exc_tb: TracebackType | None):
        self._state = False

    def __bool__(self):
        return self._state


class StateMachine:
    """
    State machine base class.
    """

    def __init__(self, states: dict[State, StateHooks],
                 instrumentation: StateMachineInstrumentationHooks | None = None):
        """Initializes a new StateMachine object.

        Args:
            states: A dictionary containing the states and their run hooks.
            instrumentation: Optional instrumentation hooks.
        """
        self._states = states
        self._instrumentation = instrumentation
        self._running: bool = False
        self._current_state: State | None = None
        self._result: Any

        self._entry = _StateMachineContextManager()
        self._run = _StateMachineContextManager()
        self._exit = _StateMachineContextManager()

    def set_initial(self, state: State):
        """Set the initial state of the state machine.

        Args:
            state: The initial state.

        Raises:
            RuntimeError: If state machine is already running or was called within state context.

        Notes:
            This must be called outside the state machine context.
        """
        if self._running:
            raise RuntimeError("Already running")
        if self._run or self._entry or self._exit:
            raise RuntimeError("Cannot initialize within state context")
        self._running = True
        self._result = None
        self._current_state = None

        with self._run:
            self.enter_state(state)

    def _invoke_transition_hook(self, prev_state: State | None, new_state: State):
        if self._instrumentation is not None:
            transition_hook = self._instrumentation.transition_hook
            if transition_hook is not None:
                transition_hook(prev_state, new_state)

    def _invoke_action_hook(self, action: StateAction):
        assert self._current_state is not None
        if self._instrumentation is not None:
            action_hook = self._instrumentation.action_hook
            if action_hook is not None:
                action_hook(self._current_state, action)

    def _run_exit(self):
        if self._current_state is None:
            return

        exit_ = self._states[self._current_state].exit
        if exit_ is not None:
            with self._exit:
                self._invoke_action_hook(StateAction.STATE_ACTION_EXIT)
                exit_()

    def _run_entry(self):
        assert self._current_state is not None
        entry = self._states[self._current_state].entry
        if entry is not None:
            with self._entry:
                self._invoke_action_hook(StateAction.STATE_ACTION_ENTRY)
                entry()

    def enter_state(self, state: State):
        """Enter a new state.

        Args:
            state: The next state to run.

        Raises:
            RuntimeError: If the state machine is not initialized, was not called from state context, or was called upon state entry or exit.
            ValueError: If the next state is not present in the state machine.

        Notes:
            This must be called from a state's run hook.
        """
        if not self._running:
            raise RuntimeError("State machine not initialized")
        if state not in self._states:
            raise ValueError(f"{state} is not present in state machine")
        if self._entry or self._exit:
            raise RuntimeError("Cannot enter new state from a state entry or state exit")
        if not self._run:
            raise RuntimeError("Entering new states must be done internally")

        self._run_exit()
        self._invoke_transition_hook(self._current_state, state)
        self._current_state = state
        self._run_entry()

    def run(self) -> bool:
        """Run the current state.

        Returns: `True` if the state machine did not terminate. `False` otherwise.
        """
        if not self._running:
            return False

        assert self._current_state is not None
        run = self._states[self._current_state].run
        assert run is not None

        with self._run:
            self._invoke_action_hook(StateAction.STATE_ACTION_RUN)
            run()

        return self._running

    def terminate(self, result: Any):
        """Terminate the state machine.

        Args:
            result: The terminating result of the state machine.

        Raises:
            RuntimeError: If the state machine was terminated from an entry or exit, or if not called from state context.

        Notes:
            This must be called from state context.
        """
        if self._entry or self._exit:
            raise RuntimeError("Cannot terminated from a state entry or state exit")
        if not self._run:
            raise RuntimeError("ETerminating must be done internally")
        self._result = result
        self._running = False

    @property
    def result(self) -> Any:
        """The termination result.

        Returns: The object from the last state machine run.
        """
        if self._running:
            raise RuntimeError("Cannot access the result while the state machine is still running")
        return self._result
