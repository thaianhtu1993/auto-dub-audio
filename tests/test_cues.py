import unittest

from backend.core.cues import Cue, parse_srt


class CueTests(unittest.TestCase):
    def test_contract(self):
        raw = "1\n00:00:01,000 --> 00:00:02,000\n<i>Chào</i>".encode()
        cue, = parse_srt(raw, 50, 3000)
        self.assertEqual((cue.start_ms, cue.end_ms, cue.spoken), (1050, 2050, "Chào"))

    def test_bom_ordinal_ids_multiline_and_overlap(self):
        raw = ("\ufeff9\r\n00:00:01,000 --> 00:00:02,000\r\n<b>Đi</b>\r\n thôi!"
               "\r\n \r\n15\r\n00:00:01,500 --> 00:00:03,000\r\n[Nhạc]")
        self.assertEqual(parse_srt(raw.encode(), -1000, 2000), [
            Cue(1, 0, 1000, "<b>Đi</b>\n thôi!", "Đi thôi!"),
            Cue(2, 500, 2000, "[Nhạc]", "[Nhạc]"),
        ])

    def test_reports_all_invalid_ordinals(self):
        raw = ("1\n00:00:00,000 --> 00:00:00,000\nA\n\n"
               "2\n00:00:00,100 --> 00:00:00,200\nB\n\n"
               "broken\n\n4\n00:00:00,100 --> 00:00:00,301\nD")
        with self.assertRaisesRegex(ValueError, "1, 3, 4"):
            parse_srt(raw.encode(), 0, 300)

    def test_duplicate_numbers(self):
        block = b"9\n00:00:00,000 --> 00:00:01,000\nA"
        with self.assertRaisesRegex(ValueError, "1, 2"):
            parse_srt(block + b"\n\n" + block, 0, 1000)

    def test_bad_inputs(self):
        for raw, message in [(b" \n", "empty"), (b"\xff", "UTF-8"),
                             (b"1\n00:00:00,000 --> 00:00:01,000\nA", "1"),
                             (b"1\n00:00:60,000 --> 00:01:02,000\nA", "1")]:
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, message):
                parse_srt(raw, -1, 70000)
