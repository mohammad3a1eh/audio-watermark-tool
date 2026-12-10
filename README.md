# Audio Editor Pro

A desktop program (Windows and Linux) to prepare audio files for publishing:

- add an **intro** and/or an **outro** clip: one clip for both, or two different clips
- add a **cover image** (album art) and **metadata** (title, artist, album, genre, year...)
- process **many files at once** with a queue, with the same settings for all of them
- export as **MP3, M4A, FLAC or WAV**, with a **Small Size** option for smaller files

The original file names are kept. Only a prefix and/or suffix is added
(`song.mp3` -> `promo_song_final.mp3`). Existing files are never overwritten
(`promo_song_final_1.mp3`, ...).

## Requirements

- Python 3.10 or newer
- **FFmpeg and FFprobe**

| System | Command |
|---|---|
| Windows | `winget install ffmpeg` (open a new terminal afterwards) |
| Ubuntu / Debian | `sudo apt install ffmpeg` |
| Fedora | `sudo dnf install ffmpeg` |
| Arch | `sudo pacman -S ffmpeg` |

The program looks for `ffmpeg` and `ffprobe` in this order: the `FFMPEG_PATH` /
`FFPROBE_PATH` environment variables, then the system `PATH`.

## Run from source

Windows:
```bat
scripts\setup_windows.bat
.venv\Scripts\python.exe main.py
```

Linux:
```bash
chmod +x scripts/*.sh
./scripts/setup_linux.sh
.venv/bin/python main.py
```

## Build a standalone program

Windows (creates `dist\AudioEditorPro\AudioEditorPro.exe`):
```bat
scripts\build_windows.bat
```

Linux (creates `dist/AudioEditorPro/AudioEditorPro`):
```bash
./scripts/build_linux.sh
```

Each build script runs the built-in self-test at the end (`--selftest`) and fails
if the FFmpeg pipeline does not work. To bundle FFmpeg for users without it, put
`ffmpeg.exe` / `ffprobe.exe` (Windows) or `ffmpeg` / `ffprobe` (Linux) in an
`ffmpeg/` folder before building. Zip the whole `dist/AudioEditorPro` folder to share it.

## Workflow

1. **Audio queue (1).** Add files or drop several at once. Up / Down change the order.
2. **Intro & Outro (2).** Placement: *Intro only*, *Outro only* or *Both*. Use one
   clip for both (tick *Use the intro file as the outro too*) or choose two different
   files. Optional silence gap between the parts.
3. **Cover & Metadata (3).** Optional JPG/PNG cover, attached to MP3, M4A and FLAC
   files (WAV cannot hold cover art). Metadata fields are written to every file.
   `{name}` in the title is replaced by each file's own name. Track numbers can count
   up from a start value.
4. **Output (4).** Format, quality (High 256 kbps, Medium 128 kbps, Small Size 64 kbps
   for MP3 and M4A), mono option, prefix and suffix, output folder.

Press **Start Processing**. Use **Preview 20 Seconds** to make a short test file
(intro + first 20 seconds of the main file + outro) and open it.

## How each file is built

1. Resample to 44.1 kHz and stereo (or mono) so all parts can be joined.
2. Concatenate: intro, optional silence, the file, optional silence, outro.
3. Encode with the chosen codec and bitrate.
4. Write the metadata (original tags are removed) and attach the cover image.

The originals are never changed.

## Project layout

```text
main.py                    entry point
core/
  formats.py               file types and output presets
  audio_engine.py          FFmpeg discovery, command builder, duration probe
  settings.py              saved settings (JSON, type-checked)
  utils.py                 file names, sizes, durations
scripts/                   setup and build scripts for Windows and Linux
AudioEditorPro.spec        PyInstaller configuration
workers/audio_worker.py    QThread queue: runs the files one by one, cancellable
widgets/                   audio queue, drop zones, progress panel
ui/                        main window and theme (same look as Video Creator Pro)
```

Settings are saved in `~/.audio_editor_pro/settings.json`.

Version 2.0 - Rewritten with Claude Haiku 5.5
This is the second version of Audio Editor Pro. The whole project was rewritten with Claude Haiku 5.5, which is Anthropic's fastest model, to rebuild the program from the first version: a new queue with per-file status, intro and outro with separate or shared clips, cover art and metadata for every file, compression presets, and Windows and Linux build scripts.

## License

MIT. FFmpeg and Qt remain under their own licenses.
