"""Experimental VieNeu v3 Turbo. Only the explicit setup command warms the cache."""
from importlib.metadata import version
import json
import os
from pathlib import Path

SDK = "3.9.0"

# Metadata from the v3 Turbo model card. Only expose SDK-installed presets.
_LABELS = {
    ("Bắc", "Nam"): "Anh Khôi|Minh Quân|Minh Đức|Mạnh Dũng|Phạm Tuyên|Thanh Bình|Xuân Vĩnh",
    ("Bắc", "Nữ"): "Mai Anh|Ngọc Huyền|Ngọc Linh|Quỳnh Anh|Trúc Ly|Đoan Trang",
    ("Trung", "Nam"): "Quang Sơn",
    ("Trung", "Nữ"): "Ngọc Trân",
    ("Nam", "Nam"): "Adam|Minh Triết|Thái Sơn|Đức Trí",
    ("Nam", "Nữ"): "Kim Thanh|Mỹ Duyên|Thùy Dung|Thục Đoan",
}


def catalog(presets: list[tuple[str, str]]) -> list[dict]:
    metadata = {name: pair for pair, names in _LABELS.items() for name in names.split("|")}
    rows = []
    for label, key in presets:
        accent, gender = metadata.get(key, metadata.get(label, ("", "")))
        rows.append(dict(id=key, label=label, accent=accent, gender=gender))
    return rows


def choose_device(cuda: bool, free_mb: int, required_mb: int) -> str:
    return "cuda" if cuda and free_mb >= required_mb else "cpu"


def _device() -> str:
    if os.getenv("DUB_DEVICE") == "cpu":
        return "cpu"
    try:
        import torch
    except ImportError:
        return "cpu"
    available = torch.cuda.is_available()
    free = torch.cuda.mem_get_info()[0] // (1024 ** 2) if available else 0
    return choose_device(available, free, 4000)


def _load(device: str):
    if version("vieneu") != SDK:
        raise ValueError(f"Install vieneu=={SDK}")
    from vieneu import Vieneu
    return Vieneu(backend="onnx") if device == "cpu" else Vieneu()


def _manifest() -> Path:
    return Path(os.getenv("DUB_VOICES", "~/.cache/auto-dub/voices.json")).expanduser()


def _model_revision() -> str:
    from huggingface_hub.constants import HF_HUB_CACHE
    repo = Path(HF_HUB_CACHE) / "models--pnnbao-ump--VieNeu-TTS-v3-Turbo"
    return (repo / "refs/main").read_text().strip()


def prepare() -> None:
    device = _device()
    engine = _load(device)
    presets = list(engine.list_preset_voices())
    engine.infer("Xin chào.", voice=presets[0][1])
    path = _manifest()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sdk=SDK, revision=_model_revision(), presets=presets)))
    print(device, path)


class VieNeu:
    def __init__(self) -> None:
        self.engine = None
        self.device = ""
        self.rows: list[dict] = []
        self.revision = ""
        if _manifest().is_file():
            data = json.loads(_manifest().read_text())
            if data["sdk"] == SDK:
                self.rows = catalog(data["presets"])
                self.revision = f"vieneu-{SDK}-v3-turbo-{data['revision']}"

    def voices(self) -> list[dict]:
        return self.rows.copy()

    def speak(self, text: str, voice: str, destination: Path) -> None:
        if not any(row["id"] == voice for row in self.rows):
            raise ValueError("VieNeu preset unavailable. See docs/voices.md")
        try:
            if self.engine is None:
                self.device = _device()
                if self.revision != f"vieneu-{SDK}-v3-turbo-{_model_revision()}":
                    raise ValueError("Model changed. Repeat voice preparation.")
            for batch in (2, 1):
                try:
                    if self.engine is None:
                        self.engine = _load(self.device)
                    if voice not in dict(self.engine.list_preset_voices()).values():
                        raise ValueError("Installed presets changed. Repeat voice preparation.")
                    audio, = self.engine.infer_batch([text], voice=voice, batch_size=batch)
                    self.engine.save(audio, str(destination))
                    return
                except RuntimeError as error:
                    if self.device != "cuda" or "out of memory" not in str(error).lower():
                        raise
                    if batch == 1:
                        raise ValueError("CUDA out of memory. Restart with DUB_DEVICE=cpu") from error
        except Exception as error:
            raise ValueError(f"Offline VieNeu synthesis failed ({error}). See docs/voices.md") from error


def create_provider() -> VieNeu:
    # Must precede imports of the model libraries which cache these flags.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    return VieNeu()


if __name__ == "__main__":
    prepare()
