# Windows desktop build

The desktop target is 64-bit Windows 10/11 with [Microsoft WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). This is an experimental installer project. A Windows build and real model check are still required.

## For the person making the installer

1. Publish the checkout including `.github/workflows/windows.yml` to the default branch on GitHub.
2. Open **Actions → Build Windows desktop installer → Run workflow** and choose the branch.
3. When the run succeeds, open its summary and download **AutoThuyetMinh-Windows-x64** from Artifacts. Extract the ZIP. The installer inside is `AutoThuyetMinh-Setup.exe`.
4. Test on a clean Windows account before sharing. The build is unsigned. Check third-party redistribution requirements before distributing Python packages and FFmpeg binaries.

For a local build, run `./windows/build.ps1` from PowerShell 7.4+ in a fresh Windows checkout with Node 22.12+, npm, NuGet CLI, x64 FFmpeg and ffprobe on PATH, .NET Framework 4.8 and Inno Setup 6 installed. Output goes to `build\AutoThuyetMinh-Setup.exe`. Move the build directory aside before repeating. The script packages a private Python runtime and Python packages, compiled React files and media tools. The small Windows GUI launcher starts the private runtime with a hidden console. The installer targets CPU inference. CUDA libraries are not bundled.

## Desktop acceptance test

- Install as a standard user. Check the Start menu and desktop shortcuts. Confirm the app opens in its own window without a browser or terminal. A second launch should display a clear error.
- Select **Download Vietnamese voices** and keep the window open. The app downloads model data and runs a separate offline sample check. Restart and verify that the presets remain available without internet.
- Select a movie and an SRT from different folders. Test cancelling a dialog, paths with spaces and Vietnamese characters, and opening an existing project after restart.
- Audition a narrator, listen to a 30-second mix, export an MKV clip and check playback in an external player. Test the five-minute option before rendering an entire film.
- Close and reopen while a job is paused. Resume it and check the final M4A and optional dual-audio MKV. Confirm that the input files stay unchanged.

## Troubleshooting

Open File Explorer and paste `%LOCALAPPDATA%\AutoThuyetMinh\Data` into its address bar. Look for `studio.log`, `launcher.log` and `setup.log`. For a voice setup failure, check free disk space and internet access, then retry. If the interface is blank, check the WebView2 Runtime. If the application says it is already open, check the taskbar and allow the previous session to finish stopping. The interface uses local port 18763.

The database, model files and caches stay in the data directory after uninstall. Keep it if you plan to reinstall. Published movie and audio files are separate, in the **Auto Thuyet Minh** folder under your Windows user profile's **Videos** directory.
