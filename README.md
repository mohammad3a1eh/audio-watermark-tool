# Audio Watermarker

Batch audio watermarking tool to add intro/outro clips to multiple tracks.

## Prerequisites

- **Python 3.10+**
- **FFmpeg**: Required by `pydub` for audio decoding/encoding.
  - Ubuntu/Debian: `sudo apt install ffmpeg`
  - macOS: `brew install ffmpeg`
  - Windows: Download from ffmpeg.org

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

1. Run the application:
   ```bash
   python main.py
   ```
2. Select a watermark file.
3. Add target audio files.
4. Configure placement, volume, fade, and gaps.
5. Select output directory and format.
6. Click **Process / Export**.
