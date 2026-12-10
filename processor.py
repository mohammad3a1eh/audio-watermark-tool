from PySide6.QtCore import QObject, Signal, QRunnable, Slot
from pydub import AudioSegment
import os

class AudioProcessorWorker(QRunnable):
    class WorkerSignals(QObject):
        progress = Signal(int)
        log = Signal(str)
        finished = Signal()

    def __init__(self, files, watermark_path, options):
        super().__init__()
        self.files = files
        self.watermark_path = watermark_path
        self.options = options
        self.signals = self.WorkerSignals()

    @Slot()
    def run(self):
        try:
            watermark = AudioSegment.from_file(self.watermark_path)
            
            # Apply watermark gain
            watermark = watermark + self.options['gain']
            
            # Apply fades
            fade_ms = self.options['fade']
            if fade_ms > 0:
                watermark = watermark.fade_in(fade_ms).fade_out(fade_ms)
            
            # Silence gap
            gap_ms = self.options['gap']
            silence = AudioSegment.silent(duration=gap_ms) if gap_ms > 0 else AudioSegment.empty()

            total = len(self.files)
            for i, file_path in enumerate(self.files):
                try:
                    main_audio = AudioSegment.from_file(file_path)
                    
                    mode = self.options['mode']
                    output_audio = main_audio

                    if mode in ['Intro Only', 'Both']:
                        output_audio = watermark + silence + output_audio
                    
                    if mode in ['Outro Only', 'Both']:
                        output_audio = output_audio + silence + watermark

                    # Export
                    fmt = self.options['format'].lower()
                    base_name = os.path.splitext(os.path.basename(file_path))[0]
                    out_path = os.path.join(self.options['output_dir'], f"{base_name}_watermarked.{fmt}")
                    
                    output_audio.export(out_path, format=fmt)
                    self.signals.log.emit(f"Successfully processed: {base_name}")
                except Exception as e:
                    self.signals.log.emit(f"Error processing {file_path}: {str(e)}")
                
                self.signals.progress.emit(int(((i + 1) / total) * 100))

        except Exception as e:
            self.signals.log.emit(f"Critical error: {str(e)}")
        
        self.signals.finished.emit()
