import math
import unittest

from backend.core.timing import fit, schedule, require_resolved
from backend.core.segments import Segment


def line(number, start, end):
    return Segment(ids=(number,), start_ms=start, end_ms=end, text="Đi!", voice="lan")


class TimingTests(unittest.TestCase):
    def test_contract(self):
        self.assertEqual(fit(100, 1100, 1200, 1.25), (1.2, False))
        self.assertEqual(fit(100, 1100, 1300, 1.25), (1.25, True))
        self.assertEqual(fit(100, 1100, 1250, 1.25), (1.25, False))

    def test_invalid_inputs(self):
        for cap in (0.9, math.nan, math.inf):
            with self.assertRaises(ValueError):
                fit(0, 100, 100, cap)
        for duration in (0, -1):
            with self.assertRaisesRegex(ValueError, "42"):
                schedule([line(42, 0, 100)], [duration], 100, 1.25)
        with self.assertRaises(ValueError):
            schedule([line(1, 0, 100)], [], 100, 1.25)

    def test_gaps_and_source_overlap(self):
        segments = [line(1, 100, 300), line(2, 900, 1550), line(3, 1500, 1600)]
        result = schedule(segments, [750, 720, 500], 2000, 1.25)
        self.assertEqual([item.speed for item in result], [1, 1.2, 1])
        self.assertEqual([item.source_overlap for item in result], [False, True, False])
        require_resolved(result)

    def test_coincident_and_end_overflow_do_not_shift_starts(self):
        segments = [line(1, 0, 300), line(2, 0, 400), line(3, 500, 900)]
        result = schedule(segments, [500, 700, 800], 1000, 1.25)
        self.assertEqual([item.segment.start_ms for item in result], [0, 0, 500])
        self.assertEqual([item.required_speed for item in result], [math.inf, 1.4, 1.6])
        with self.assertRaisesRegex(ValueError, "1.*inf.*2.*1.4.*3.*1.6"):
            require_resolved(result)
