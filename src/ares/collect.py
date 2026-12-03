from ares_iq.signal_hound import SM200C, SM435C, SmConfigs, GpsModel, sm_get_device_list, SmDevice, GpsState, \
    SmDeviceType, SmStartTime
from ares_lora import LoraSerial, LoraException, LoraLedState, LoraCodingRate, \
    LoraSpreadingFactor, LoraBandwidth, SettingId, BleState
import threading
from datetime import timedelta
from pathlib import Path
import logging
from weakref import WeakSet
from typing import Callable, Any
import ares_iq_ext
import enum
import dataclasses
from queue import Queue
from .statemachine import StateHooks, StateMachine, State

logger = logging.getLogger("ares_receiver")
_instances = WeakSet()


class ReceiverStates(State):
    INIT_S0 = "init"
    CONFIGURATION_S1 = "configuration"
    PUSH_CONFIGS_S2 = "push_configs"
    PUSH_CONFIGS_FAIL_S3 = "push_configs_fail"
    TIME_SYNC_S4 = "time_sync"
    TIME_SYNC_FAIL_S5 = "time_sync_fail"
    PUSH_START_S6 = "push_start"
    PUSH_START_FAIL_S7 = "push_start_fail"
    COLLECT_DATA_S8 = "collect_data"
    MOVE_DATA_S9 = "move_data"
    FINALIZE_RUN_S10 = "finalize_run"


class AresCollectorMaster(StateMachine):
    def __init__(self, lora_dev: LoraSerial):
        super().__init__({
            ReceiverStates.INIT_S0: StateHooks(self._init_pre, self._init_run, None),
            ReceiverStates.CONFIGURATION_S1: StateHooks(None, self._configuration_run, None),
            ReceiverStates.PUSH_CONFIGS_S2: StateHooks(None, self._push_configs_run, None),
            ReceiverStates.PUSH_CONFIGS_FAIL_S3: StateHooks(None, self._push_config_fail_run, None),
            ReceiverStates.TIME_SYNC_S4: StateHooks(self._time_sync_pre, self._time_sync_run, None),
            ReceiverStates.TIME_SYNC_FAIL_S5: StateHooks(None, self._time_sync_fail_run, None),
            ReceiverStates.PUSH_START_S6: StateHooks(None, self._push_start_run, None),
            ReceiverStates.PUSH_START_FAIL_S7: StateHooks(None, self._push_start_fail_run, None),
            ReceiverStates.COLLECT_DATA_S8: StateHooks(self._collect_data_pre, self._collect_data_run, None),
            ReceiverStates.MOVE_DATA_S9: StateHooks(self._move_data_pre, self._move_data_run, None),
            ReceiverStates.FINALIZE_RUN_S10: StateHooks(None, self._finalize_run, None),
        })
        self._dev = lora_dev

        self._start_received = threading.Event()
        self._start_delay: int = 0
        self._config_queue: Queue[dict[str, float | int]] = Queue()

    def _config_changed_event(self, config_key: str, config_value: float | int):
        if config_key == "center_freq" or config_key == "bandwidth" or config_key == "ref_level":
            self._config_queue.put({config_key: config_value})

    def _ble_start_message_event(self, delay: int):
        self._start_delay = delay
        self._start_received.set()

    def _init_pre(self) -> None:
        # TODO: Check if running first
        self._dev.reboot(delay=5)

        self._dev.register_config_changed_event_hook(self._config_changed_event)
        self._dev.register_ble_start_event_hook(self._ble_start_message_event)

        self._dev.start_driver()
        self._start_received.clear()

    def _init_run(self) -> None:
        self._dev.led(0, state=LoraLedState.BLINK)
        self._dev.led(1, state=LoraLedState.ON)
        self._dev.ble_state(BleState.ON)
        self.enter_state(ReceiverStates.CONFIGURATION_S1)

    def _configuration_run(self) -> None:
        # TODO: clear config queue & check

        if self._start_received.is_set():
            self.enter_state(ReceiverStates.PUSH_CONFIGS_S2)
        else:
            self.enter_state(ReceiverStates.CONFIGURATION_S1)

    def _push_configs_run(self) -> None:
        # TODO: Implement me
        pass

    def _push_config_fail_run(self) -> None:
        self.terminate("Failed to push configurations to neighbors")

    def _time_sync_pre(self) -> None:
        # TODO: Set timeout time
        pass

    def _time_sync_run(self) -> None:
        # TODO: Implement me
        pass

    def _time_sync_fail_run(self) -> None:
        self.terminate("Failed to synchronize time bases in time")

    def _push_start_run(self) -> None:
        # TODO: Implement me
        pass

    def _push_start_fail_run(self) -> None:
        self._dev.abort(broadcast=True)
        self.terminate("One or more nodes failed to receive the start message")

    def _collect_data_pre(self) -> None:
        self._dev.ble_state(BleState.OFF)
        self._dev.led(0, state=LoraLedState.OFF)
        self._dev.led(1, state=LoraLedState.FADE)

    def _collect_data_run(self) -> None:
        # TODO: Implement me
        pass

    def _move_data_pre(self) -> None:
        self._dev.led(0, state=LoraLedState.BLINK)
        self._dev.led(1, state=LoraLedState.OFF)

    def _move_data_run(self) -> None:
        # TODO: Implement me
        pass

    def _finalize_run(self) -> None:
        self._dev.led(0, state=LoraLedState.OFF)
        self._dev.led(1, state=LoraLedState.ON)
        self.terminate("Success")
