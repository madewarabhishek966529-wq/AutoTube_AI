# Phase 3 — Video Engine (Day 6–9)

**Goal:** script JSON → validated 1080×1920 MP4 with voice + word-highlight captions. Still no upload.

## 3.1 Voice (`voice.py`)
```python
from kokoro import KPipeline
import numpy as np, soundfile as sf
pipe = KPipeline(lang_code="a")          # a=US English, b=UK, h=Hindi (verify in Kokoro README)
chunks = [a for _, _, a in pipe(text, voice="af_heart", speed=1.0)]
sf.write(path, np.concatenate(chunks), 24000)
```
- Synthesize the full narration in one file (hook + beats + outro) for natural flow.
- Measure duration with `soundfile`. Gate: **15–55 s**, else shorten script and retry.
- Fallback: Piper → (personal-use only) edge-tts. Keep engine behind an interface `synth(text)->Path`.

## 3.2 Captions (`captions.py`)
```python
from faster_whisper import WhisperModel
m = WhisperModel(os.getenv("WHISPER_MODEL","base"), device="cpu", compute_type="int8")
segs,_ = m.transcribe(wav, word_timestamps=True, language=lang)
words = [(w.word.strip(), w.start, w.end) for s in segs for w in s.words]
```
Build an `.ass` file: group 2–4 words per line, bold, ~80 px at PlayRes 1080×1920, outline 4, bottom margin ≈ 420 px (stay clear of YouTube's bottom UI), one active-word highlight via `\k` or per-word events. Bundle a free font (SIL-OFL, e.g. Montserrat; **Noto Sans Devanagari** for Hindi) in `assets/fonts/` and pass `fontsdir`.

## 3.3 Visuals (`visuals.py`)
For each beat compute `beat_duration` (proportional to word count; scale to total audio length).
1. Pexels Videos API: `GET https://api.pexels.com/videos/search?query=…&orientation=portrait&per_page=10` with header `Authorization: <key>`. Pick a file ≥1080 wide, duration ≥ beat_duration (else loop).
2. Pixabay fallback; 3. fallback: Pillow gradient + `on_screen_text` card, animated with `zoompan`.
- Cache downloads by id; never reuse the same clip twice within one video; avoid reusing same clip within last N videos.
- Write each asset's `source_url`, `provider`, `license` to `assets`.
- Respect rate limits: sleep/backoff with `tenacity`.

## 3.4 Render (`render.py`) — FFmpeg via `subprocess.run([...], check=True)`
Per clip:
```
ffmpeg -y -stream_loop -1 -i in.mp4 -t {dur} \
 -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1" \
 -an -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p clip_01.mp4
```
Concat (`concat.txt` with `file 'clip_01.mp4'` lines):
```
ffmpeg -y -f concat -safe 0 -i concat.txt -c copy video_raw.mp4
```
Final mux + burn captions + loudness:
```
ffmpeg -y -i video_raw.mp4 -i voice.wav \
 -vf "ass=subs.ass:fontsdir=assets/fonts" \
 -af "loudnorm=I=-16:TP=-1.5:LRA=11" \
 -map 0:v -map 1:a -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p -r 30 \
 -c:a aac -b:a 128k -ar 44100 -shortest -movflags +faststart out.mp4
```
Optional music: place a CC0 file in `assets/music/`, mix at −24 dB with `amix`/`sidechaincompress`. Off by default.

## 3.5 Validate (`validate.py`) — `ffprobe -v error -print_format json -show_streams -show_format`
Hard-fail unless: 1080×1920, `h264`, `aac`, 30 fps ±0.5, duration 15–59 s, has audio, size < 100 MB, `ffmpeg -v error -i out.mp4 -f null -` prints nothing. Soft-warn: `blackdetect`/`silencedetect` hits > 1.5 s.

## Tests
- render a 5-second fixture with local test clips (no network) and validate it
- validator rejects a 16:9 file, a 70 s file, a silent file
- caption builder produces monotonic timestamps, ≤4 words/line

## Definition of done
`run-daily --dry-run` outputs `storage/<date>/out.mp4` that plays on your phone, captions readable, audio not clipping, validator green.

## Prompt to paste
> Implement Phase 3 from docs/06_PHASE3_VIDEO_ENGINE.md. Use Kokoro, faster-whisper, Pexels (+Pixabay, +Pillow fallback) and FFmpeg only. Persist every stage output and asset license row so a crash resumes without redoing TTS.
