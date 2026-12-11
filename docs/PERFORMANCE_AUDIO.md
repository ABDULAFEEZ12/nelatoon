# Audio, voice and performance foundation

The milestone: give Nelatoon two characters and a short dialogue scene, and it produces a
synchronized animated performance. That means voices, reactions, sound effects, ambience,
music and an intentional silence.

```
PerformanceScript (core/performance/script.py)
  -> VoiceProvider.generate_voice()        providers/voice/   mock | elevenlabs (cached by request hash)
  -> build_timeline()                      measured beat times, words, emphasis, pauses (frame-quantised)
  -> staged_plan()                         an ordinary ScenePlan built from EXISTING actions
  -> compile_plan(performance=perf)        the frozen A-D solver, then the lip pass (lipsync.py)
  -> mix()                                 core/audio/mixer.py, 44.1 kHz mono, deterministic
  -> runner.render_video(audio=mix.wav)    the existing Blender FFmpeg path, now muxing AAC
```

## Where it sits

- **Above A–D.** The director only *schedules* actions the solver already has:
  - glance and notice (eyelines aimed at the other character's real face height);
  - think, pause, nod, shake_head, surprised, confused, laugh;
  - expressions.

  It holds each character's look through short gaps, so the solver never snaps back to its rest gaze.
- **Lip pass.** It runs after the solver, only when `compile_plan(..., performance=...)` is given.
  - Inside voiced beats it drives `open/wide/O/tight` from the voice's character timing through
    `face.VISEMES`, one frame ahead of the audio and smoothed.
  - Expression keys (smile, frown) and everything outside speech are left as the solver produced them.
- **Audio mux.** Blender's render mode takes an optional `audio` override, which adds a sound strip
  and switches on AAC. Without it the output is unchanged.

## Voice profiles

The cast spec's `voice` block holds:
- `speed`, `pitch_hz`, `energy`, `emotional_range`, `pause_style` (clipped / normal / drawn_out);
- `delivery` (free text);
- provider knobs (`stability`, `similarity`, `style`);
- `provider_voices` (provider → voice id).

The voice block is not part of the locked visual identity.

- **Tunde:** slow (0.9), low, drawn-out pauses, animated.
- **Ngozi:** quick (1.12), high, clipped, flat.

## Providers

- **`mock`** is offline and deterministic: a buzzy syllable "voice" with real timing. Tests and CI
  use it; it costs nothing.
- **`elevenlabs`** calls `POST /v1/text-to-speech/{voice_id}/with-timestamps?output_format=pcm_44100`,
  which returns PCM plus per-character timestamps.
  - Its key is `ELEVENLABS_API_KEY` in `.env`, read through settings as a secret.
  - A missing or rejected key raises `MissingCredentials` and never echoes the key.
- **Choosing:** set `VOICE_PROVIDER=mock|elevenlabs` in `.env`, or pass `--provider` to the prototype runner.
- **Cache:** `dist/voice_cache/<provider>/<hash>.wav|json`. Each line is generated once; reruns are byte-identical.

## Mix layers and levels (`core/audio/mixer.py`)

| layer | level (dBFS) | notes |
|---|---|---|
| dialogue | −16 (speech RMS-matched) | |
| reaction | −17 | |
| sfx | −21 | foreground (phone notification) |
| environment | −36 | generator hum outside |
| ambience | −32 | ceiling fan room tone, student chatter; ducks −6 dB under speech |
| music | −24 | sting; ducks −9 dB under speech |

- **Silence windows:** everything except the dialogue layer fades out (40 ms), leaving room tone at
  about −52 dB. The pause is heard as silence (the QC requires below −50 dBFS RMS).
- **Safety trim:** applied above −1 dBFS and reported.
- **Length:** the master is exactly the video's length (frames ÷ 24).

Sounds are synthesized deterministically in `core/audio/synth.py`:
- `phone_notification`
- `ceiling_fan`
- `generator_hum`
- `student_chatter`
- `sting_fail`

There is no sound library yet.

## Running it

```
python tests/performance_prototype.py dist/performance/mock --provider mock
python tests/performance_prototype.py dist/performance/elevenlabs --provider elevenlabs
```

Outputs:
- `timing.json` (performance metadata and timing hash);
- `plan.json`, `scene_graph.json`;
- `mix.wav`, `video.mp4`;
- `qc.json` (mix and MP4 checks).

## Known limitations

- The frozen motion QC counts deliberate nods and head-shakes as "jitter". The director skips
  automatic emphasis nods for low-energy delivery, but a head-shake reaction still trips the
  warning. QC is unchanged.
- The mock voice is not speech; it proves timing and sync only.
- One prototype scene; reactions are voiced through the provider using the `REACTIONS` table texts.
