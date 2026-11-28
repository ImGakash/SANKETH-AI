"""
╔══════════════════════════════════════════════════════════════════════════╗
║          SANKETH-AI  |  Phase 1: Speech Transcription Engine            ║
║              [RNNoise + Silero VAD + Faster-Whisper]                     ║
║                                                                          ║
║  Pipeline:                                                               ║
║    Press & Hold 'S' (>0.3s) → Audio Capture (sounddevice)                ║
║              → RNNoise (neural background noise suppression)             ║
║              → Silero VAD (voice activity verification)                  ║
║              → Faster-Whisper (high-accuracy speech-to-text)             ║
║              → transcribed.json (persistent history)                     ║
╚══════════════════════════════════════════════════════════════════════════╝
"""

import os
import sys
import json
import time
import uuid
import ctypes
import threading
import queue
import logging
import warnings
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import sounddevice as sd

try:
    import keyboard
    HAS_KEYBOARD_LIB = True
except ImportError:
    HAS_KEYBOARD_LIB = False

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

# ─────────────────────────── Logging Setup ───────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("SANKETH-AI")

# ─────────────────────────── Configuration ───────────────────────────────────
SAMPLE_RATE        = 16000          # 16 kHz audio rate
CHANNELS           = 1              # Mono microphone input
BLOCK_SIZE         = 512            # Frames per audio callback (~32ms)
MIN_HOLD_DURATION  = 0.3            # Minimum hold duration (seconds) to trigger transcription
MAX_HOLD_DURATION  = 60.0           # Maximum recording clip duration (seconds)
VK_KEY_S           = 0x53           # Virtual Key code for 'S' key on Windows
WHISPER_MODEL      = "base.en"      # Cached locally; 'base.en' provides optimal speed + accuracy
WHISPER_DEVICE     = "cpu"          # 'cpu' | 'cuda'
WHISPER_COMPUTE    = "int8"         # Quantized CPU inference for fast processing
_ROOT_DIR          = Path(__file__).resolve().parent.parent
HISTORY_FILE       = _ROOT_DIR / "data_requirements" / "transcribed.json"


# ═════════════════════════════════════════════════════════════════════════════
#  KEY DETECTION (Low-latency Win32 API + keyboard fallback)
# ═════════════════════════════════════════════════════════════════════════════

def is_s_key_pressed() -> bool:
    """
    Checks if the 'S' key is currently pressed down.
    Uses Win32 GetAsyncKeyState (low latency, works globally across all windows)
    with keyboard.is_pressed as a reliable fallback.
    """
    try:
        if ctypes.windll.user32.GetAsyncKeyState(VK_KEY_S) & 0x8000:
            return True
    except Exception:
        pass

    if HAS_KEYBOARD_LIB:
        try:
            return keyboard.is_pressed('s')
        except Exception:
            pass

    return False


# ═════════════════════════════════════════════════════════════════════════════
#  MODULE LOADERS
# ═════════════════════════════════════════════════════════════════════════════

def load_rnnoise():
    """
    Loads the RNNoise neural noise suppressor.
    RNNoise utilizes a recurrent neural network (GRU) to eliminate ambient noise
    while preserving voice formants.
    """
    try:
        from pyrnnoise import RNNoise
        log.info("🔊 Initializing RNNoise neural noise suppressor …")
        denoiser = RNNoise(SAMPLE_RATE)
        log.info("✅ RNNoise ready (active real-time noise cancellation).")
        return denoiser
    except ImportError:
        log.warning("⚠️  pyrnnoise not installed. Run: pip install pyrnnoise")
        return None
    except Exception as exc:
        log.warning(f"⚠️  RNNoise failed to initialize ({exc}) — running in bypass mode.")
        return None


def load_vad():
    """
    Loads the Silero VAD (Voice Activity Detector) model locally.
    Evaluates speech probability to verify genuine human voice.
    """
    try:
        import torch
        log.info("🎙️  Loading Silero VAD (Voice Activity Detector) …")
        from silero_vad import load_silero_vad
        vad_model = load_silero_vad()
        log.info("✅ Silero VAD ready.")
        return vad_model
    except Exception as exc:
        log.warning(f"⚠️  Silero VAD fallback notice ({exc}) — running in pass-through mode.")
        return None


def load_whisper():
    """
    Loads Faster-Whisper ASR engine with quantized inference.
    """
    try:
        from faster_whisper import WhisperModel
        log.info(f"⚡ Loading Faster-Whisper [{WHISPER_MODEL}] on {WHISPER_DEVICE} ({WHISPER_COMPUTE}) …")

        try:
            model = WhisperModel(
                WHISPER_MODEL,
                device=WHISPER_DEVICE,
                compute_type=WHISPER_COMPUTE,
                local_files_only=True,
            )
        except Exception:
            model = WhisperModel(
                WHISPER_MODEL,
                device=WHISPER_DEVICE,
                compute_type=WHISPER_COMPUTE,
            )

        log.info(f"✅ Faster-Whisper ready [{WHISPER_MODEL}].")
        return model
    except ImportError:
        log.error("❌ faster-whisper not installed. Run: pip install faster-whisper")
        sys.exit(1)
    except Exception as exc:
        log.error(f"❌ Failed to load Whisper: {exc}")
        sys.exit(1)


# ═════════════════════════════════════════════════════════════════════════════
#  HISTORY MANAGER
# ═════════════════════════════════════════════════════════════════════════════

class TranscriptionHistory:
    """
    Manages transcribed.json with thread-safe persistence.

    Schema:
        [
          {
            "transcription_id": "<uuid>",
            "transcribed_text":  "<text>",
            "timestamp":         "<ISO-8601>",
            "duration_sec":      <float>
          }
        ]
    """

    def __init__(self, path: Path = HISTORY_FILE):
        self.path = path
        self._lock = threading.Lock()
        self._ensure_file()

    def _ensure_file(self):
        if not self.path.exists():
            self.path.write_text("[]", encoding="utf-8")
            log.info(f"📄 Initialized history file: {self.path.resolve()}")

    def append(self, text: str, duration_sec: float = 0.0) -> dict:
        entry = {
            "transcription_id": str(uuid.uuid4()),
            "transcribed_text":  text.strip(),
            "timestamp":         datetime.now().isoformat(timespec="seconds"),
            "duration_sec":      round(duration_sec, 2),
        }
        with self._lock:
            data = self._load()
            data.append(entry)
            self._save(data)
        return entry

    def _load(self) -> list:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, FileNotFoundError):
            return []

    def _save(self, data: list):
        self.path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def print_last(self, n: int = 5):
        data = self._load()
        recent = data[-n:] if len(data) >= n else data
        print("\n─── Recent Transcriptions in transcribed.json ───")
        if not recent:
            print("  (No transcriptions yet)")
        for entry in recent:
            print(f"  [{entry.get('timestamp', '')}] ({entry.get('duration_sec', 0)}s) #{entry.get('transcription_id', '')[:8]}:")
            print(f"    \"{entry.get('transcribed_text', '')}\"")
        print("─────────────────────────────────────────────────\n")


# ═════════════════════════════════════════════════════════════════════════════
#  AUDIO PROCESSING PIPELINE
# ═════════════════════════════════════════════════════════════════════════════

class VoiceTranscriptionPipeline:
    """
    Coordinates:
      1. Microphone capture during 'S' key hold
      2. RNNoise suppression (removes background ambient noise)
      3. Silero VAD (verifies human speech)
      4. Faster-Whisper (accurate ASR decoding)
      5. History logging
    """

    def __init__(
        self,
        whisper_model,
        rnnoise_denoiser=None,
        vad_model=None,
        history: Optional[TranscriptionHistory] = None,
        on_transcription=None,
    ):
        self.whisper          = whisper_model
        self.denoiser         = rnnoise_denoiser
        self.vad_model        = vad_model
        self.history          = history or TranscriptionHistory()
        self.on_transcription = on_transcription

        self.audio_q: queue.Queue = queue.Queue()
        self._running             = False
        self._stream              = None

        if self.vad_model is not None:
            import torch
            self._torch = torch
        else:
            self._torch = None

    # ── RNNoise Denoising ─────────────────────────────────────────────────────

    def _denoise(self, audio: np.ndarray) -> np.ndarray:
        """
        Applies RNNoise recurrent neural filter to audio.
        Maintains sample alignment and normalizes back to float32 [-1.0, 1.0].
        """
        if self.denoiser is None:
            return audio

        try:
            # Ensure float32 in [-1.0, 1.0]
            audio_f32 = np.clip(audio, -1.0, 1.0).astype(np.float32)
            frames = [frame for _, frame in self.denoiser.denoise_chunk(audio_f32, partial=True)]
            if not frames:
                return audio

            # Concatenate frames along channel axis and convert from int16 scale to float32
            clean_audio = np.squeeze(np.concatenate(frames, axis=1)).astype(np.float32) / 32768.0
            return np.clip(clean_audio, -1.0, 1.0)
        except Exception as exc:
            log.debug(f"RNNoise filtering exception: {exc}")
            return audio

    # ── Silero VAD Check ──────────────────────────────────────────────────────

    def _contains_speech(self, audio: np.ndarray) -> bool:
        """
        Verifies if the audio contains genuine human voice using Silero VAD.
        Prevents processing pure silence, key taps, or ambient thuds.
        """
        if self.vad_model is None:
            return True

        try:
            tensor = self._torch.tensor(audio, dtype=self._torch.float32)
            chunk_size = 512
            num_chunks = len(audio) // chunk_size
            if num_chunks == 0:
                return True

            speech_chunks = 0
            for i in range(num_chunks):
                chunk = tensor[i * chunk_size : (i + 1) * chunk_size]
                prob = self.vad_model(chunk, SAMPLE_RATE).item()
                if prob >= 0.35:
                    speech_chunks += 1
                    if speech_chunks >= 2:  # Found at least ~64ms of speech
                        return True

            return speech_chunks > 0
        except Exception:
            return True

    # ── Whisper Transcription ─────────────────────────────────────────────────

    def _transcribe(self, audio: np.ndarray, duration: float) -> Optional[str]:
        """
        Transcribes speech audio with Faster-Whisper.
        Tuned for accuracy (beam_size=5, best_of=5, temperature=0.0) and fast pace.
        """
        try:
            segments, info = self.whisper.transcribe(
                audio,
                beam_size=5,
                best_of=5,
                temperature=0.0,
                vad_filter=False,  # Silero VAD already validated
                word_timestamps=False,
            )
            text = " ".join(seg.text for seg in segments).strip()
            return text if text else None
        except Exception as exc:
            log.error(f"Whisper transcription error: {exc}")
            return None

    # ── Audio Callback ────────────────────────────────────────────────────────

    def _audio_callback(self, indata, frames, time_info, status):
        if status:
            log.debug(f"Audio buffer status: {status}")
        self.audio_q.put(indata[:, 0].copy())

    # ── Press-and-Hold Listener Loop ──────────────────────────────────────────

    def _listener_loop(self):
        """
        Continuously polls the 'S' key and accumulates audio chunks.
        Audio is strictly captured between key press and key release.
        """
        is_recording = False
        press_time = 0.0
        current_clip: list[np.ndarray] = []

        while self._running:
            key_down = is_s_key_pressed()

            # Drain pending audio blocks from microphone stream
            chunks = []
            while not self.audio_q.empty():
                try:
                    chunks.append(self.audio_q.get_nowait())
                except queue.Empty:
                    break

            # ── Event: 'S' pressed DOWN ──
            if key_down and not is_recording:
                is_recording = True
                press_time = time.time()
                current_clip.clear()
                print("\n🔴 [RECORDING] 'S' key held down... Speak now!", flush=True)

            # ── While 'S' is held ──
            if is_recording:
                if chunks:
                    current_clip.extend(chunks)

                elapsed = time.time() - press_time
                if elapsed >= MAX_HOLD_DURATION:
                    print(f"\n⏱️ Max duration of {MAX_HOLD_DURATION}s reached. Auto-processing...", flush=True)
                    key_down = False

            # ── Event: 'S' RELEASED ──
            if not key_down and is_recording:
                is_recording = False
                hold_duration = time.time() - press_time

                # Check minimum threshold
                if hold_duration < MIN_HOLD_DURATION:
                    print(f"⚠️ [DISCARDED] 'S' key held for {hold_duration:.2f}s (< {MIN_HOLD_DURATION}s minimum).", flush=True)
                    current_clip.clear()
                    continue

                print(f"⏹️ [PROCESSING] Released after {hold_duration:.2f}s. Enhancing & transcribing...", flush=True)

                if not current_clip:
                    print("⚠️ No audio captured in buffer.", flush=True)
                    continue

                raw_audio = np.concatenate(current_clip, axis=0).astype(np.float32)
                current_clip.clear()

                # Step 1: RNNoise suppression
                clean_audio = self._denoise(raw_audio)

                # Step 2: Silero VAD voice verification
                if not self._contains_speech(clean_audio):
                    print("🔇 [SILERO VAD] No speech detected in audio. Skipped.\n", flush=True)
                    continue

                # Step 3: Faster-Whisper ASR
                text = self._transcribe(clean_audio, hold_duration)

                if text:
                    entry = self.history.append(text, duration_sec=hold_duration)
                    tid = entry["transcription_id"][:8]
                    ts = entry["timestamp"]
                    dur = entry["duration_sec"]
                    print(f"\n✨ [{ts}] ({dur}s) #{tid}")
                    print(f"   💬 \"{entry['transcribed_text']}\"\n", flush=True)
                    if self.on_transcription:
                        try:
                            self.on_transcription(entry["transcribed_text"])
                        except Exception as hook_err:
                            log.error(f"Error in on_transcription callback: {hook_err}")
                else:
                    print("⚠️ Audio transcribed as empty (no recognizable words).\n", flush=True)

            time.sleep(0.015)

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def start(self):
        self._running = True

        listener_thread = threading.Thread(
            target=self._listener_loop,
            name="PressHoldListener",
            daemon=True,
        )
        listener_thread.start()

        device_info = sd.query_devices(kind='input')
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            blocksize=BLOCK_SIZE,
            dtype="float32",
            callback=self._audio_callback,
        )
        self._stream.start()
        log.info(f"🎤 Microphone active: {device_info['name']}")

    def stop(self):
        self._running = False
        if self._stream:
            self._stream.stop()
            self._stream.close()
        log.info("🛑 Pipeline stopped.")


# ═════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═════════════════════════════════════════════════════════════════════════════

def print_banner():
    print("""
╔══════════════════════════════════════════════════════════════╗
║         SANKETH-AI  |  Speech Transcription Engine           ║
║       [RNNoise + Silero VAD + Faster-Whisper Pipeline]       ║
║                                                              ║
║  Controls:                                                   ║
║    👉 Press and HOLD 'S' key to record your voice            ║
║    👉 RELEASE 'S' key when done speaking                     ║
║    👉 Minimum hold time : 0.3s (quick taps are ignored)      ║
║                                                              ║
║  Pipeline :  'S' Key → RNNoise → Silero VAD → Whisper        ║
║  Storage  :  transcribed.json                                ║
╚══════════════════════════════════════════════════════════════╝
""")


def main():
    print_banner()

    # Load modules
    rnnoise_denoiser = load_rnnoise()
    vad_model        = load_vad()
    whisper_model    = load_whisper()

    history = TranscriptionHistory(HISTORY_FILE)

    pipeline = VoiceTranscriptionPipeline(
        whisper_model=whisper_model,
        rnnoise_denoiser=rnnoise_denoiser,
        vad_model=vad_model,
        history=history,
    )

    pipeline.start()
    print("\n✅ System is READY!")
    print("👉 Hold down the 'S' key and speak. Release when finished.")
    print("👉 Press Ctrl+C at any time to exit.\n")

    try:
        while True:
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\n\nShutting down pipeline …")
        pipeline.stop()
        print(f"\n📂 All transcriptions saved to: {HISTORY_FILE.resolve()}")
        history.print_last(n=10)


if __name__ == "__main__":
    main()
