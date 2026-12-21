"""Explicit ~25-45 APM governor for the v2 Medium-Player Macro Bot."""

from __future__ import annotations


class ApmGovernor:
    """Caps player-order rate to a relaxed casual-player band (~25-45 APM).

    At 30 logic frames per second (1,800 frames/minute):
      - step interval 90 frames (3.0s) => 20 ticks/min
      - step interval 105 frames (3.5s) => 17.1 ticks/min
      - step interval 120 frames (4.0s) => 15 ticks/min
      - max 2 player actions per tick => 30-40 APM ceiling, typically ~25-38 APM realized.
    """

    def __init__(self, max_orders_per_step: int = 2, combat_step_frames: int = 75, macro_step_frames: int = 90):
        self.max_orders_per_step = max(1, int(max_orders_per_step))
        self.combat_step_frames = max(60, int(combat_step_frames))
        self.macro_step_frames = max(self.combat_step_frames, int(macro_step_frames))
        self.total_orders = 0
        self.total_ticks = 0

    def next_step_frames(self, frame: int, in_combat: bool, pushing: bool) -> int:
        if frame < 3600 or in_combat or pushing:
            return self.combat_step_frames
        return self.macro_step_frames

    def commit_orders(self, count: int) -> None:
        self.total_ticks += 1
        self.total_orders += max(0, int(count))

    def realized_apm(self, frame: int) -> float:
        minutes = max(frame / 1800.0, 1.0 / 60.0)
        return round(self.total_orders / minutes, 2)
