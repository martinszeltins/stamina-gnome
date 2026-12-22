"""The speed graph of the result dialog (``CGraphWnd``, ``CResultDlg::RecalcGraph``).

The X axis is the session time in seconds, the Y axis the typing speed
reached so far; a light line marks the session's average speed.
"""

from dataclasses import dataclass

from ..core.typing import calc_speed
from .graph import GraphView, round_half_up

POINTS = 50


@dataclass(frozen=True)
class TrendData:
    points: list[tuple[int, int]]  # (time in ms, speed)
    max_time_ms: int
    min_speed: int
    max_speed: int
    average_speed: int


def compute_trend(
    moments: list[int], char_count: int, time_ms: int, average_speed: int, cpm: bool
) -> TrendData:
    """Speed after each part of the session (``CResultDlg::RecalcGraph``, trend view)."""

    def moment(chars: int) -> int:
        return moments[min(max(chars, 1), len(moments)) - 1]

    def speed_unit(speed: int) -> int:
        return speed if cpm else round_half_up(speed / 5)

    count = char_count - 1
    full_time_ms = time_ms
    time_mod = full_time_ms % 1000
    long_end = False

    if time_mod < 500 or full_time_ms > 60000:
        full_time_ms -= time_mod
        # Characters typed after the last whole second are left out.
        while count > 1 and moment(count) > full_time_ms:
            count -= 1
    else:
        full_time_ms += 1000 - time_mod
        long_end = True

    graph_count = POINTS
    step = count / graph_count
    if step < 1:
        graph_count = count
        step = 1

    chars = round_half_up(step)
    times = [moment(chars)]
    speeds = [speed_unit(calc_speed(chars, times[0]))]
    min_speed = max_speed = speeds[0]

    for i in range(1, graph_count):
        chars = round_half_up(step * (i + 1))
        times.append(moment(chars))
        speed = calc_speed(chars, times[i])
        speeds.append(speed_unit(speed))
        min_speed = min(min_speed, speed)
        max_speed = max(max_speed, speed)

    min_speed = min(min_speed, average_speed)
    max_speed = max(max_speed, average_speed)

    # The line ends exactly at the session's end and average speed.
    times[-1] = time_ms if long_end else full_time_ms
    speeds[-1] = average_speed

    return TrendData(list(zip(times, speeds)), full_time_ms, min_speed, max_speed, average_speed)


class TrendGraph(GraphView):
    """The result dialog's graph: X is the session time, labelled in seconds."""

    __gtype_name__ = "StaminaTrendGraph"

    def set_data(self, data: TrendData) -> None:
        self.set_values(
            data.points,
            (0, data.max_time_ms),
            (data.min_speed, data.max_speed),
            average=data.average_speed,
            labels_in_seconds=True,
        )
