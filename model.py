"""
Shared state for the clock and control panel.
Single source of truth; no background threads; use Tk after() for timer.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional


class ClockState(Enum):
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"


@dataclass
class TimeBlock:
    """One block in the time queue: title + duration in seconds."""
    title: str
    duration_seconds: int

    def to_dict(self) -> dict:
        return {"title": self.title, "duration_seconds": self.duration_seconds}

    @staticmethod
    def from_dict(d: dict) -> "TimeBlock":
        return TimeBlock(
            title=d.get("title", ""),
            duration_seconds=int(d.get("duration_seconds", 0)),
        )


@dataclass
class AppModel:
    """Shared model for clock window and control panel."""

    # Clock display
    current_seconds: int = 0
    state: ClockState = ClockState.STOPPED
    current_title: str = ""
    current_message: str = ""
    current_image_path: Optional[str] = None  # path to image shown below time
    # When set, message/image auto-hide after this many seconds (counted down every second)
    message_display_seconds_remaining: Optional[int] = None
    image_display_seconds_remaining: Optional[int] = None

    # Time queue
    queue: list[TimeBlock] = field(default_factory=list)
    current_block_index: int = -1  # -1 = not playing from queue

    # Display settings
    clock_font_size: int = 72
    warning_threshold_seconds: int = 60
    critical_threshold_seconds: int = 30
    show_wall_clock: bool = False  # when True, main display shows current time (e.g. 22:52)

    # Callbacks when model changes (e.g. for UI refresh)
    _listeners: list[Callable[[], None]] = field(default_factory=list, repr=False)

    def add_listener(self, callback: Callable[[], None]) -> None:
        self._listeners.append(callback)

    def _notify(self) -> None:
        for cb in self._listeners:
            try:
                cb()
            except Exception:
                pass

    def set_clock_state(self, state: ClockState) -> None:
        self.state = state
        self._notify()

    def set_current_seconds(self, seconds: int) -> None:
        self.current_seconds = max(0, seconds)
        self._notify()

    def add_seconds(self, seconds: int) -> None:
        self.set_current_seconds(self.current_seconds + seconds)

    def subtract_seconds(self, seconds: int) -> None:
        self.set_current_seconds(self.current_seconds - seconds)

    def set_current_title(self, title: str) -> None:
        self.current_title = title
        self._notify()

    def set_current_message(self, message: str, duration_seconds: Optional[int] = None) -> None:
        self.current_message = message
        self.message_display_seconds_remaining = duration_seconds
        self._notify()

    def set_current_image_path(self, path: Optional[str], duration_seconds: Optional[int] = None) -> None:
        self.current_image_path = path
        self.image_display_seconds_remaining = duration_seconds if path else None
        self._notify()

    def set_queue(self, blocks: list[TimeBlock]) -> None:
        self.queue = list(blocks)
        self._notify()

    def set_current_block_index(self, index: int) -> None:
        self.current_block_index = index
        self._notify()

    def set_clock_font_size(self, size: int) -> None:
        self.clock_font_size = max(12, min(200, size))
        self._notify()

    def set_warning_threshold_seconds(self, seconds: int) -> None:
        self.warning_threshold_seconds = max(0, seconds)
        self._notify()

    def set_critical_threshold_seconds(self, seconds: int) -> None:
        self.critical_threshold_seconds = max(0, seconds)
        self._notify()

    def set_show_wall_clock(self, show: bool) -> None:
        self.show_wall_clock = show
        self._notify()

    def tick_display_durations(self) -> None:
        """
        Decrement message/image display timers every second. When one hits 0, clear that message/image.
        Call from the same 1-second timer as the clock (so "5 sec" = 5 real seconds).
        """
        changed = False
        if self.message_display_seconds_remaining is not None:
            self.message_display_seconds_remaining -= 1
            if self.message_display_seconds_remaining <= 0:
                self.message_display_seconds_remaining = None
                self.current_message = ""
                changed = True
        if self.image_display_seconds_remaining is not None:
            self.image_display_seconds_remaining -= 1
            if self.image_display_seconds_remaining <= 0:
                self.image_display_seconds_remaining = None
                self.current_image_path = None
                changed = True
        if changed:
            self._notify()

    def tick(self) -> bool:
        """
        Decrement clock by 1 second when running. Call from timer (e.g. after(1000)).
        Returns True if countdown reached 0 and caller may advance queue.
        """
        if self.state != ClockState.RUNNING:
            return False
        if self.current_seconds <= 0:
            return True
        self.set_current_seconds(self.current_seconds - 1)
        return self.current_seconds == 0

    def advance_to_next_queue_block(self) -> bool:
        """
        If we're playing from queue and current block is done, load next block and start.
        Returns True if a next block was loaded, False if queue ended or not in queue mode.
        """
        if self.current_block_index < 0 or not self.queue:
            return False
        next_index = self.current_block_index + 1
        if next_index >= len(self.queue):
            self.current_block_index = -1
            self.set_clock_state(ClockState.STOPPED)
            return False
        block = self.queue[next_index]
        self.set_current_block_index(next_index)
        self.set_current_title(block.title)
        self.set_current_seconds(block.duration_seconds)
        self.set_clock_state(ClockState.RUNNING)
        return True
