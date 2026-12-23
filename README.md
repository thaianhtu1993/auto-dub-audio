# auto-dub-audio · Auto Thuyết Minh

Turn a movie and Vietnamese subtitles into a narrated soundtrack. You hear a Vietnamese voice over the quieter original dialogue, music and sound effects. The app reads an existing translation, so you need both a movie and a matching Vietnamese subtitle file ending in `.srt`.

**Development build.** Automated tests used synthetic audio. Real Vietnamese speech and the complete browser workflow still need verification. Try a short preview before a full movie. See [test results](docs/validation.md).

## Windows desktop · no WSL or terminal

**The installer must be built first.** This checkout includes the [Windows build workflow and instructions](docs/windows.md). The Windows installer has not yet been built or tested here.

1. Once you have the installer, double-click **AutoThuyetMinh-Setup.exe** and follow the prompts. You need 64-bit Windows with [Microsoft WebView2](https://developer.microsoft.com/microsoft-edge/webview2/).
2. Double-click **Auto Thuyết Minh** on your desktop. On first launch, click **Download Vietnamese voices**. Leave the app open and connected while it downloads and checks the model.
3. Click **Select movie** and **Select Vietnamese SRT**, then **Open project**. You can pick files directly from Windows drives.
4. Choose a line and narrator. Try **Preview voice**, then **Preview mix** with **30 seconds** selected. Use **Export MKV clip** to check picture sync.
5. Click **Generate full mix** and use **Open exports folder** to find your files. On future launches just double-click the desktop shortcut.

The Windows installer targets CPU processing. Continue below only if you prefer the developer setup.

### Compare voice expression

Select a line ending in “…” with a gap after it. Try **Preview voice** in **Standard**, then **Cinematic**. Standard keeps the original pace before auto timing. **Natural** gently speeds up questions and exclamations and slows down trailing pauses when time allows. Cinematic makes larger changes and also uses the gap before the next line. These settings adjust tempo only. They do not analyze the actors’ emotions.

Use **Preview mix** to hear the result with auto timing. The project saves your choice for previews and exports and reuses cached speech.

### If a line runs long

Auto timing checks each generated line against your maximum speech speed. It uses gaps between lines and can move narration by up to 250 ms without changing subtitle timestamps. The count during generation is preliminary.

If **Timing needs review** appears, select a listed cue, shorten **Spoken text**, and retry the preview or full mix. You can also raise **Maximum speech speed** if the faster delivery sounds comfortable. Keep the project cache to reuse unchanged narration. The app waits to export until every line fits.

## Already installed on WSL2?

Open **Ubuntu** from the Windows Start menu and paste this command.

```bash
cd ~/auto-dub-audio && bash start.sh
```

Wait for **Application startup complete**, then open [Auto Thuyết Minh](http://127.0.0.1:8000) in your Windows browser. Keep Ubuntu open during processing. When finished, click the Ubuntu window and press **Ctrl+C** to stop the app.

## Optional developer setup on Windows with WSL2

These instructions use Ubuntu on WSL2, which runs Linux tools inside Windows. The first setup needs internet access and an administrator account. Start with the CPU. You can [enable an NVIDIA GPU](docs/voices.md) later.

### 1. Open Ubuntu

If you already use Ubuntu on WSL2, skip to step 2. Otherwise, search for **PowerShell** in the Windows Start menu, right-click it, choose **Run as administrator** and run this command.

```powershell
wsl --install -d Ubuntu
```

Restart Windows when prompted. Open **Ubuntu** from Start and create a Linux username and password. The password stays invisible while you type. See [Microsoft's WSL installation guide](https://learn.microsoft.com/en-us/windows/wsl/install) if installation fails.

**Run all remaining commands in Ubuntu.** Copy one box at a time, paste with Ctrl+Shift+V or right-click, press Enter and wait for the prompt to return. If a command fails, stop and check the troubleshooting table below.

### 2. Install the tools

This installs Git for downloading the app, FFmpeg for processing movies and Python tools for the voice engine. Enter your Ubuntu password when asked.

```bash
sudo apt update
sudo apt install -y git ffmpeg python3-venv ca-certificates curl libsndfile1
```

Install Node.js for building the browser interface. Skip this box if you already have Node 22.12 or newer and npm. This uses [nvm](https://github.com/nvm-sh/nvm) in your home folder.

```bash
export NVM_DIR="$HOME/.nvm"
if [ ! -s "$NVM_DIR/nvm.sh" ]; then
  git clone --depth 1 --branch v0.40.3 https://github.com/nvm-sh/nvm.git "$NVM_DIR"
fi
source "$NVM_DIR/nvm.sh"
nvm install 22
node --version
npm --version
```

### 3. Download the app

If you already have the project, open its folder in Ubuntu instead. Replace `~/auto-dub-audio` throughout this guide with your actual project folder. The GitHub command requires the repository to have been published and your account to have access.

```bash
cd ~
git clone https://github.com/thaianhtu1993/auto-dub-audio.git
cd ~/auto-dub-audio
```

If you received **auto-dub-audio.bundle** instead, put it in your Ubuntu home folder and use these commands **instead of** the GitHub download.

```bash
cd ~
git clone ~/auto-dub-audio.bundle auto-dub-audio
cd ~/auto-dub-audio
```

### 4. Install the app and prepare a voice

Run these commands in the folder containing this README. [uv](https://docs.astral.sh/uv/guides/install-python/) sets up a separate Python 3.11 environment for this app.

```bash
python3 -m venv .setup-tools
.setup-tools/bin/python -m pip install uv
.setup-tools/bin/uv venv --python 3.11 --seed .venv
source .venv/bin/activate
python -m pip install -e '.[test,voice]'
(cd frontend && npm install && npm run build)
```

Download the voice model and generate a short sample. Allow time for the download to finish.

```bash
DUB_DEVICE=cpu python -m backend.adapters.vieneu
DUB_DEVICE=cpu python tests/voice_check.py
```

The check prints a path ending in `check.wav`. To hear it, type `explorer.exe "$(wslpath -w /tmp)"` in Ubuntu, then search for `check.wav` and double-click the newest result. You should hear “Chuyến phà cuối cùng sắp rời bến.” If no sample appears, see the [voice setup guide](docs/voices.md).

### 5. Add your movie and start the app

```bash
mkdir -p ~/Movies
explorer.exe "$(wslpath -w ~/Movies)"
```

In the File Explorer window, copy your movie and matching Vietnamese subtitle file into the folder. For example, use `My Movie.mkv` and `My Movie.vi.srt`. Then run this in the same Ubuntu window.

```bash
bash start.sh
```

When you see **Application startup complete**, open [the studio](http://127.0.0.1:8000). Your completed files go into the **Dubbed** folder inside **Movies**. The first export creates it.

**Already have movies on a Windows drive?** To avoid copying them, use this command each time you start the app instead. The example uses the Windows folder `D:\Movies` and saves to `D:\Movies\Dubbed`. Replace the drive letter and folder as needed.

```bash
DUB_INPUT="/mnt/d/Movies" bash start.sh
```

## Your first 30-second test

1. Click **Browse files**, choose your movie and SRT, then click **Open project**.
2. Select a line where someone is talking. Choose a narrator and click **Preview voice**. Press Play in the audio player.
3. Choose **30 seconds** and click **Preview mix**. Listen for clear narration and quieter background dialogue.
4. Click **Export MKV clip** to check the timing with the picture. Open the saved file in VLC or mpv.
5. When satisfied, click **Generate full mix**. Leave the MKV box unchecked for a smaller audio-only file. Check **Also save dual-audio MKV** if you want one movie file you can open directly.

## Troubleshooting

| What you see | What to try |
| --- | --- |
| Browser cannot connect | Keep Ubuntu open, check for startup errors and use http://127.0.0.1:8000 after startup completes. |
| No voices available | In the project folder run `source .venv/bin/activate`, repeat the two voice commands in step 4, then restart the app. |
| Movie missing | Check the Movies path printed at startup. The app only lists files inside that folder. |
| Invalid subtitles | Save the SRT as UTF-8. Check the listed line numbers and confirm the subtitle release matches the movie. |
| Timing conflicts | Shorten the spoken text for the indicated line. For two lines at the exact same start time, combine or retime them in a copy of the SRT. |
| GPU memory error | Stop the server with Ctrl+C and run `DUB_DEVICE=cpu bash start.sh`. |
| npm missing after reopening Ubuntu | Run `source ~/.nvm/nvm.sh` and `nvm use 22` if you installed Node in step 2. |
| Cannot publish on a Windows drive | Run `DUB_INPUT="/mnt/d/Movies" DUB_OUTPUT="$HOME/Movies/Dubbed" bash start.sh` to save on Linux instead. |

## Make a mix

1. Choose **Browse files**, pick the movie and subtitle, then open the project. If the SRT is out of sync, adjust its offset in milliseconds. Positive values delay speech. Invalid cues must be corrected before processing.
2. Select the original audio track, a narrator and a line. Audition it. Consecutive subtitle fragments may share one spoken segment. A spoken edit changes the narration only.
3. Preview 30 seconds or five minutes. Audio previews skip video decoding. Export an MKV clip for a sync check in an external player. The clip ends at the movie boundary if less time remains.
4. If speech overruns its slot, shorten the indicated spoken text or raise the speed limit. Resolve conflicts before the full render. Change the original volume to adjust how much background is audible during speech.
5. Generate the full mix. The M4A contains narration and background. Load it as an external audio track or enable the MKV option for a selectable mix alongside the original tracks. Full MKV requires compatible streams. Its video is copied. A preview clip may encode only its selected range.
6. Keep the server running during processing. Pause and cancellation take effect at stage boundaries. Resume reuses completed clips. Reopen the same browser origin after a restart. Clearing a project's cache removes previews and reusable clips while retaining published files.

Exports use exclusive hard links from temporary files in the destination directory. If the mounted drive rejects hard links, choose a Linux output folder. Existing names receive a numeric suffix. Keep enough room for the original movie size plus audio when making a complete MKV.

## Development

```bash
python -m unittest discover -v
DUB_LONG_TEST=1 python -m unittest -v tests.test_acceptance
(cd frontend && npm test && npm run build)
```

Tests use generated media and a test-only tone. No movie or trained model is committed. HTTP tests require the test dependencies. See [agent guidance](AGENTS.md), [design](docs/superpowers/specs/2026-12-22-auto-thuyet-minh-design.md) and [implementation plan](docs/superpowers/plans/2026-12-22-auto-thuyet-minh.md).
