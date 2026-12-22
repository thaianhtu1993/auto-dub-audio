import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from backend.adapters.vieneu import choose_device, create_provider, catalog


class VoiceTests(unittest.TestCase):
    def test_device(self):
        self.assertEqual(choose_device(True, 7000, 4000), "cuda")
        self.assertEqual(choose_device(True, 3999, 4000), "cpu")
        self.assertEqual(choose_device(False, 7000, 4000), "cpu")

    @patch.dict(os.environ, {"DUB_VOICES": "/missing/catalog.json"})
    def test_missing(self):
        provider = create_provider()
        self.assertEqual(provider.voices(), [])
        with self.assertRaises(ValueError):
            provider.speak("Xin chào", "missing", Path("unused.wav"))

    def test_catalog(self):
        known, unknown = catalog([("Mai Anh", "ma"), ("Other", "other")])
        self.assertEqual((known["accent"], known["gender"]), ("Bắc", "Nữ"))
        self.assertEqual(unknown["accent"], "")

    @patch.dict(os.environ, {"DUB_VOICES": "/missing/catalog.json"})
    def test_success(self):
        provider = create_provider()
        self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")
        provider.rows = catalog([("Mai Anh", "ma")])
        engine = provider.engine = Mock()
        engine.list_preset_voices.return_value = [("Mai Anh", "ma")]
        engine.infer_batch.return_value = ["waveform"]
        provider.speak("Chào", "ma", Path("unused.wav"))
        engine.infer_batch.assert_called_once_with(["Chào"], voice="ma", batch_size=2)
        engine.save.assert_called_once_with("waveform", "unused.wav")

    @patch.dict(os.environ, {"DUB_VOICES": "/missing/catalog.json"})
    def test_retry(self):
        provider = create_provider()
        provider.rows = catalog([("Mai Anh", "ma")])
        provider.device = "cuda"
        engine = provider.engine = Mock()
        engine.list_preset_voices.return_value = [("Mai Anh", "ma")]
        engine.infer_batch.side_effect = RuntimeError("CUDA out of memory")
        with self.assertRaisesRegex(ValueError, "DUB_DEVICE=cpu"):
            provider.speak("Chào", "ma", Path("unused.wav"))
        self.assertEqual([c.kwargs["batch_size"] for c in engine.infer_batch.call_args_list], [2, 1])
        engine.save.assert_not_called()
