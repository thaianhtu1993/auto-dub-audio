import unittest
from dataclasses import FrozenInstanceError

from backend.core.segments import group
from backend.core.cues import Cue


class SegmentTests(unittest.TestCase):
    def test_narrator_and_spoken_edit(self):
        cues = [Cue(1, 0, 500, "Đi?", "Đi?"), Cue(2, 510, 900, "Ừ.", "Ừ.")]
        a, b = group(cues, "lan", {2: "Vâng."})
        self.assertEqual((a.voice, b.text, b.ids), ("lan", "Vâng.", (2,)))
        self.assertEqual(b.voice, "lan")
        self.assertIsNone(b.speaker)
        self.assertEqual(cues[1].display, "Ừ.")
        with self.assertRaises(FrozenInstanceError):
            b.voice = "mai"

    def test_fragment_chain_and_edit_preserve_bounds_and_ids(self):
        cues = [
            Cue(2, 100, 500, "<i>Nếu</i>", "Nếu"),
            Cue(4, 650, 800, "trời", "trời"),
            Cue(5, 800, 900, "mưa…", "mưa…"),
        ]
        original, = group(cues, "lan", {})
        self.assertEqual(original.text, "Nếu trời mưa…")
        self.assertEqual(original.warnings, ())
        edited, = group(cues, "lan", {2: "Mưa rồi!"})
        self.assertEqual(edited.ids, (2, 4, 5))
        self.assertEqual((edited.start_ms, edited.end_ms, edited.text), (100, 900, "Mưa rồi!"))

    def test_boundaries(self):
        for gap, left, right in [
            (-1, "Tôi", "đi"), (151, "Tôi", "đi"),
            *[(0, "Đi" + mark, "Ừ") for mark in (".", "!", "?", "…", "?”")],
            *[(0, "Tôi", mark + " Ừ") for mark in ("-", "—", "–")],
        ]:
            with self.subTest(gap=gap, left=left, right=right):
                cues = [Cue(1, 0, 500, left, left), Cue(2, 500 + gap, 900, right, right)]
                self.assertEqual(len(group(cues, "lan", {})), 2)

    def test_stage_direction_preserved_and_flagged(self):
        cues = [Cue(1, 0, 500, "Tôi", "Tôi"), Cue(2, 510, 900, "[cười]", "[cười]")]
        _, direction = group(cues, "lan", {})
        self.assertEqual(direction.text, "[cười]")
        self.assertTrue(direction.warnings)

    def test_blank_edit_cannot_omit_dialogue(self):
        with self.assertRaisesRegex(ValueError, "segment 7"):
            group([Cue(7, 0, 100, "Ừ", "Ừ")], "lan", {7: " "})
