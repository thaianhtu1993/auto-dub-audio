"""Windows desktop host. Import native GUI libraries only on launch."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

from backend.adapters.process import FLAGS
from backend.api.files import kind

ROOT = Path(__file__).resolve().parents[1]
PORT = 18763  # Stable origin retains the last project across launches.


class Desktop:
    def __init__(self, home, picker):
        self.home = home
        self.picker = picker
        self.token = secrets.token_urlsafe(32)
        self.files = {}

    def pick(self, expected):
        if expected not in ("movie", "srt"):
            raise ValueError("Unsupported file type")
        path = self.picker(expected)
        if path is None:
            return None
        path = path.resolve(strict=True)
        if kind(path) != expected:
            raise ValueError("Select a supported " + expected + " file")
        key = secrets.token_urlsafe(24)
        self.files[key] = path
        return dict(id=key, name=path.name, kind=expected)

    def resolve(self, key, expected):
        path = self.files.get(key)
        if not path or path.resolve() != path or kind(path) != expected:
            raise ValueError("Select this file again in the Windows dialog")
        return path

    def prepare(self):
        # The running server stays offline. Only the explicit download child
        # can fetch weights. Verify a fresh offline process before activation.
        env = os.environ.copy()
        for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):
            env.pop(key, None)
        catalog = Path(env["DUB_VOICES"]).expanduser()
        catalog.parent.mkdir(parents=True, exist_ok=True)
        with (tempfile.TemporaryDirectory(dir=catalog.parent) as temp,
              (self.home/"setup.log").open("w",encoding="utf-8") as log):
            candidate = Path(temp)/"voices.json"
            env["DUB_VOICES"] = str(candidate)
            for command in (["-s","-m","backend.adapters.vieneu"], ["-s","-m","backend.voice_check"]):
                result = subprocess.run(
                    [sys.executable,*command], cwd=ROOT, env=env, creationflags=FLAGS,
                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                )
                if result.returncode:
                    raise ValueError(f"Voice setup failed. See {log.name}")
            candidate.replace(catalog)


def run(home):
    import uvicorn
    import webview
    from backend.api.app import create_app

    if not (ROOT/"frontend/dist/index.html").is_file():
        raise RuntimeError("The desktop interface is missing. Reinstall the app.")
    if (ROOT/"tools").is_dir():
        os.environ["PATH"] = str(ROOT/"tools")+os.pathsep+os.environ["PATH"]
    os.environ.setdefault("DUB_VOICES",str(home/"voices.json"))
    os.environ.setdefault("HF_HOME",str(home/"models"))
    os.environ.setdefault("PYTHONUTF8","1")
    for tool in ("ffmpeg","ffprobe"):
        subprocess.run([tool,"-version"],stdout=subprocess.DEVNULL,check=True,creationflags=FLAGS)

    def pick(category):
        pattern = ("Movies (*.mkv;*.mp4;*.mov;*.avi;*.webm;*.m4v;*.ts)"
                   if category=="movie" else "Subtitles (*.srt)")
        files = window.create_file_dialog(webview.FileDialog.OPEN, file_types=(pattern,))
        return Path(files[0]) if files else None

    desktop = Desktop(home, pick)
    output = Path.home()/"Videos"/"Auto Thuyet Minh"
    api = create_app(home=home,output=output,desktop=desktop)
    config = uvicorn.Config(api, log_config=None, access_log=False, lifespan="on")
    server = uvicorn.Server(config)
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1",PORT))
        except OSError as exc:
            raise RuntimeError("Auto Thuyết Minh may already be open. Check the taskbar.") from exc
        thread = threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            deadline = time.monotonic()+30
            while not server.started:
                if not thread.is_alive() or time.monotonic()>deadline:
                    raise RuntimeError("The local studio did not start. Check the app log.")
                time.sleep(.05)
            window = webview.create_window(
                "Auto Thuyết Minh", f"http://127.0.0.1:{PORT}/launch/{desktop.token}",
                width=1180,height=820,min_size=(740,540),background_color="#0D1016",
                confirm_close=True,
            )
            webview.start(gui="edgechromium", private_mode=False,
                          icon=str(ROOT / "AutoThuyetMinh.ico"), storage_path=str(home / "webview"))
        finally:
            server.should_exit = True
            thread.join()


if __name__ == "__main__":
    import ctypes
    import logging
    try:
        home = Path(os.environ["LOCALAPPDATA"])/"AutoThuyetMinh"/"Data"
        home.mkdir(parents=True,exist_ok=True)
        logging.basicConfig(filename=home/"studio.log",level=logging.INFO,encoding="utf-8")
        run(home)
    except Exception as error:
        logging.exception("Desktop startup")
        ctypes.windll.user32.MessageBoxW(None,str(error)+"\nSee %LOCALAPPDATA%\\AutoThuyetMinh\\Data\\studio.log",
                                         "Auto Thuyết Minh",16)
        sys.exit(1)
