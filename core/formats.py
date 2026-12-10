"""File types and output presets (no Qt)."""

AUDIO_EXTENSIONS = (".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".oga", ".opus",
                    ".wma", ".aiff", ".aif")
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")

FORMATS = ("mp3", "m4a", "flac", "wav")
QUALITIES = ("High", "Medium", "Small Size")
PLACEMENTS = ("Intro only", "Outro only", "Both")

CODECS = {"mp3": "libmp3lame", "m4a": "aac", "flac": "flac", "wav": "pcm_s16le"}
LOSSY = ("mp3", "m4a")
BITRATES = {"High": "256k", "Medium": "128k", "Small Size": "64k"}
