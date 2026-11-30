"""TikTok-rhythm tooling: loudness mastering, hook overlay, short caption
chunks, timeline-preserving transitions."""

from __future__ import annotations

from pathlib import Path

import pytest

from picturelock.burn_subtitles import _srt_to_ass, fit_content, tiktok_canvas
from picturelock.context import PipelineContext
from picturelock.ffmpeg_runner import ffmpeg_bin, ffprobe_bin, probe_duration, run
from picturelock.loudnorm import LoudnessTarget, loudnorm, measure_loudness, parse_loudnorm_json
from picturelock.mix_audio import _split_into_chunks
from picturelock.pipeline import Pipeline
from picturelock.stages import ConcatStage, DiscoverStage

SRT = "1\n00:00:00,000 --> 00:00:01,500\nHola barrio.\n"


def _clip(out: Path, seconds: float, *, audio_db: float | None = None, seed: int = 0) -> None:
    args = [ffmpeg_bin(), "-y", "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=320x240:rate=30"]
    if audio_db is not None:
        # Fixed-seed pink noise: broadband program material, deterministic.
        args += ["-f", "lavfi", "-i", f"anoisesrc=d={seconds}:c=pink:seed={seed},volume={audio_db}dB"]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    args += ["-c:a", "aac", "-shortest"] if audio_db is not None else ["-an"]
    run([*args, str(out)])


def test_parse_loudnorm_json_from_stderr() -> None:
    stderr = 'noise\n[Parsed_loudnorm_0 @ 0x1]\n{\n\t"input_i" : "-25.65",\n\t"input_tp" : "-7.92"\n}\n'
    assert parse_loudnorm_json(stderr)["input_i"] == "-25.65"
    with pytest.raises(RuntimeError):
        parse_loudnorm_json("no json here")


# seed=1 is a real case where the AAC encode alone pushed true peak from -1.5
# (loudnorm's PCM output) to +0.1 dBTP — the post-encode correction must catch it.
@pytest.mark.parametrize("seed", [0, 1])
def test_loudnorm_hits_target_and_is_idempotent(tmp_path: Path, seed: int) -> None:
    src = tmp_path / "quiet.mp4"
    _clip(src, 6, audio_db=-30, seed=seed)
    out = tmp_path / "loud.mp4"

    # Raw (not mix-audio) material: the compressor path.
    target = LoudnessTarget(compress=True)
    loudnorm(video_path=src, output_path=out, target=target)
    integrated, true_peak = measure_loudness(out)
    assert abs(integrated - (-14.0)) <= 1.0
    assert true_peak <= -1.5 + 0.1

    mtime = out.stat().st_mtime_ns
    loudnorm(video_path=src, output_path=out, target=target)  # cache hit: nothing re-encoded
    assert out.stat().st_mtime_ns == mtime


def test_loudnorm_passes_digital_silence_through(tmp_path: Path) -> None:
    src = tmp_path / "silent.mp4"
    run([
        ffmpeg_bin(), "-y",
        "-f", "lavfi", "-i", "testsrc=duration=2:size=320x240:rate=30",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
        "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(src),
    ])
    out = loudnorm(video_path=src, output_path=tmp_path / "out.mp4")
    assert abs(probe_duration(out) - probe_duration(src)) < 0.05


def test_hook_is_centered_on_the_content() -> None:
    canvas = fit_content(tiktok_canvas(), 1080, 1350)
    ass = _srt_to_ass(SRT, canvas, hook="¿Quién paga?", hook_seconds=2.0)
    assert "Style: Hook," in ass
    assert f"\\pos({canvas.width // 2},{canvas.card_y})" in ass
    assert canvas.card_y < canvas.height * 0.4  # fill layout: upper third, off the subject
    assert "Dialogue: 1,0:00:00.00,0:00:02.00,Hook" in ass
    assert "¿Quién paga?" in ass
    assert "Hook" not in _srt_to_ass(SRT, canvas).split("[Events]")[1]


@pytest.mark.parametrize("max_words", [1, 2, 3])
def test_short_caption_chunks(max_words: int) -> None:
    text = "Las grúas prometen progreso a precio de burbuja."
    chunks = _split_into_chunks(text, max_words)
    assert all(len(c.split()) <= max_words for c in chunks)
    assert " ".join(chunks) == text  # never drops or reorders script words


def test_transitions_preserve_the_timeline(tmp_path: Path) -> None:
    rec, build = tmp_path / "rec", tmp_path / "build"
    rec.mkdir()
    _clip(rec / "01-a.mp4", 1)
    _clip(rec / "02-b.mp4", 2)
    _clip(rec / "03-c.mp4", 1.5)

    ctx = PipelineContext(input_dir=rec, output_dir=build, transition="fade", transition_seconds=0.3)
    Pipeline([DiscoverStage(), ConcatStage()]).run(ctx)
    assert abs(probe_duration(build / "trimmed.mp4") - 4.5) < 0.1


@pytest.mark.parametrize("transition", ["fade", None])
def test_audio_longer_than_video_never_drops_clips(tmp_path: Path, transition: str | None) -> None:
    """Recorded clips whose audio outlasts the picture (container 2.6 s, video
    2.0 s) used to make xfade drop whole clips (2.3 s out of 7.8 s)."""
    rec, build = tmp_path / "rec", tmp_path / "build"
    rec.mkdir()
    for n, size in enumerate(["320x240", "320x240", "160x120"], start=1):  # last one forces normalize
        run([
            ffmpeg_bin(), "-y",
            "-f", "lavfi", "-i", f"testsrc=duration=2:size={size}:rate=30",
            "-f", "lavfi", "-i", "sine=duration=2.6",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(rec / f"0{n}.mp4"),
        ])

    ctx = PipelineContext(input_dir=rec, output_dir=build, transition=transition)
    Pipeline([DiscoverStage(), ConcatStage()]).run(ctx)
    expected = sum(c.duration for c in ctx.clips)  # the timeline cut_log promises
    assert abs(probe_duration(build / "trimmed.mp4") - expected) < 0.1


def test_normalized_concat_keeps_beat_lengths_frame_exact(tmp_path: Path) -> None:
    """Clips cut on a 72 BPM grid (5 beats = 125 frames = 4.1667 s) went through
    `trim=duration=4.167`, which let frame 125 (pts 4.1667 < 4.167) slip in: every
    5- and 8-beat clip gained a frame and the cuts drifted off the music grid."""
    rec, build = tmp_path / "rec", tmp_path / "build"
    rec.mkdir()
    for n, size in enumerate(["320x240", "320x240", "160x120"], start=1):  # last one forces normalize
        run([
            ffmpeg_bin(), "-y", "-f", "lavfi", "-i", f"testsrc=size={size}:rate=30",
            "-frames:v", "125", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(rec / f"0{n}.mp4"),
        ])

    Pipeline([DiscoverStage(), ConcatStage()]).run(PipelineContext(input_dir=rec, output_dir=build))
    out = run([
        ffprobe_bin(), "-v", "error", "-count_frames", "-select_streams", "v",
        "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(build / "trimmed.mp4"),
    ])
    assert int(out.stdout.strip()) == 375


def test_toggling_transitions_never_serves_a_stale_cache(tmp_path: Path) -> None:
    rec, build = tmp_path / "rec", tmp_path / "build"
    rec.mkdir()
    _clip(rec / "01-a.mp4", 1)
    _clip(rec / "02-b.mp4", 1)

    def concat(transition: str | None) -> str:
        ctx = PipelineContext(input_dir=rec, output_dir=build, transition=transition)
        Pipeline([DiscoverStage(), ConcatStage()]).run(ctx)
        return next(line for line in ctx.log_lines if line.startswith("concat"))

    assert "rebuilt" in concat(None)
    assert "rebuilt" in concat("fade")
    assert "rebuilt" in concat(None)  # must not reuse the old stream-copy sentinel
    assert "cached" in concat(None)


def test_similarity_keeps_accented_words_whole() -> None:
    from picturelock.transcribe import _normalize, _similarity_ratio

    assert _normalize("Las grúas, vacías.") == ["las", "grúas", "vacías"]
    assert _similarity_ratio("Las grúas vacías", "las grúas vacías") == 1.0


def test_bundle_language_is_voted_by_duration() -> None:
    from picturelock.transcribe import _detect_bundle_language

    # One short phrase misdetected as Portuguese must not win over the bundle.
    assert _detect_bundle_language([("pt", 2.1), ("es", 3.0), ("es", 2.8)]) == "es"
    assert _detect_bundle_language([(None, 1.0)]) is None


def test_loudnorm_explains_a_missing_audio_stream(tmp_path: Path) -> None:
    src = tmp_path / "mute.mp4"
    _clip(src, 1)  # video only
    with pytest.raises(RuntimeError, match="no audio stream"):
        loudnorm(video_path=src, output_path=tmp_path / "out.mp4")


def test_emit_srt_honours_words_per_chunk(tmp_path: Path) -> None:
    import json

    from picturelock.mix_audio import emit_srt_for_voiceover

    bundle = tmp_path / "vo"
    bundle.mkdir()
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=duration=2", str(bundle / "phrase-01.mp3")])
    (bundle / "manifest.json").write_text(json.dumps({"phrases": [{
        "id": 1, "start": 0, "end": 3, "audioFile": "phrase-01.mp3",
        "recordedDurationSeconds": 2.0,
        "text": "Las grúas prometen progreso a precio de burbuja.",
    }]}), encoding="utf-8")

    srt = emit_srt_for_voiceover(voiceover_dir=bundle, output_path=tmp_path / "o.srt", words_per_chunk=3)
    cues = [b.splitlines()[2] for b in srt.read_text(encoding="utf-8").strip().split("\n\n")]
    assert cues == ["Las grúas prometen", "progreso a precio", "de burbuja."]


def _band_rms_db(path: Path, start: float, dur: float, freq: int = 440) -> float:
    import re as _re
    r = run([
        ffmpeg_bin(), "-hide_banner", "-ss", str(start), "-t", str(dur), "-i", str(path),
        "-af", f"bandpass=f={freq}:width_type=q:w=8,astats=metadata=0",
        "-vn", "-f", "null", "-",
    ])
    return float(_re.findall(r"RMS level dB:\s*(-?[\d.]+|-inf)", r.stderr)[-1])


def test_music_bed_is_ducked_under_the_voice_and_fills_the_timeline(tmp_path: Path) -> None:
    import json

    from picturelock.mix_audio import mix_audio

    video = tmp_path / "silent.mp4"
    _clip(video, 4)
    bundle = tmp_path / "vo"
    bundle.mkdir()
    # Voice: 1.5 s of noise above 3 kHz (stays out of the 440 Hz measuring band).
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "anoisesrc=d=1.5:c=white:seed=3,highpass=f=3000,volume=-6dB",
         str(bundle / "phrase-01.mp3")])
    (bundle / "manifest.json").write_text(json.dumps({"phrases": [{
        "id": 1, "start": 0, "end": 4, "audioFile": "phrase-01.mp3",
        "recordedDurationSeconds": 1.5, "text": "Hola barrio.",
    }]}), encoding="utf-8")
    music = tmp_path / "bed.mp3"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=6", str(music)])

    out = mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4",
                    music_path=music, music_below_voice=0.0)

    assert abs(probe_duration(out) - 4.0) < 0.15  # bed trimmed to the timeline
    under_voice = _band_rms_db(out, 0.4, 0.9)
    alone = _band_rms_db(out, 2.4, 0.6)
    assert alone - under_voice >= 4.0  # ducked while the voice speaks, released after


def test_music_bed_defaults_well_under_the_voice(tmp_path: Path) -> None:
    """Default: the released bed sits ~20 LU under the narration, whatever the
    bed's own master level (a hot -10 LUFS-ish sine here)."""
    import json

    from picturelock.mix_audio import DEFAULT_MUSIC_BELOW_VOICE, mix_audio

    video = tmp_path / "silent.mp4"
    _clip(video, 6)
    bundle = tmp_path / "vo"
    bundle.mkdir()
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "anoisesrc=d=2:c=pink:seed=5,volume=-18dB",
         str(bundle / "phrase-01.mp3")])
    (bundle / "manifest.json").write_text(json.dumps({"phrases": [{
        "id": 1, "start": 0, "end": 6, "audioFile": "phrase-01.mp3",
        "recordedDurationSeconds": 2.0, "text": "Hola barrio.",
    }]}), encoding="utf-8")
    music = tmp_path / "bed.mp3"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=8", str(music)])

    out = mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4", music_path=music)

    def window_lufs(start: float, dur: float) -> float:
        seg = tmp_path / f"w{start}.m4a"
        run([ffmpeg_bin(), "-y", "-ss", str(start), "-t", str(dur), "-i", str(out), "-vn", "-c:a", "aac", str(seg)])
        return measure_loudness(seg)[0]

    voice_in_mix = window_lufs(0.2, 1.6)   # the leveled voice as it plays (bed ducked)
    bed_released = window_lufs(3.0, 2.0)   # voice ended at 2 s; release is 400 ms
    assert abs((voice_in_mix - bed_released) - DEFAULT_MUSIC_BELOW_VOICE) <= 2.0


def test_mastering_keeps_the_bed_well_under_the_voice(tmp_path: Path) -> None:
    """Regression: compressing the finished mix shrank the voice-to-bed gap
    ~9 dB. mix-audio levels the voice bus; loudnorm stays linear."""
    import json

    from picturelock.mix_audio import mix_audio

    video = tmp_path / "silent.mp4"
    _clip(video, 6)
    bundle = tmp_path / "vo"
    bundle.mkdir()
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "anoisesrc=d=2.5:c=pink:seed=7,volume=-20dB",
         str(bundle / "phrase-01.mp3")])
    (bundle / "manifest.json").write_text(json.dumps({"phrases": [{
        "id": 1, "start": 0, "end": 6, "audioFile": "phrase-01.mp3",
        "recordedDurationSeconds": 2.5, "text": "Hola barrio.",
    }]}), encoding="utf-8")
    music = tmp_path / "bed.mp3"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=8", str(music)])

    mixed = mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4", music_path=music)
    mastered = loudnorm(video_path=mixed, output_path=tmp_path / "master.mp4")

    def gap(path: Path) -> float:
        def lufs(start: float, dur: float) -> float:
            seg = tmp_path / f"{path.stem}-{start}.m4a"
            run([ffmpeg_bin(), "-y", "-ss", str(start), "-t", str(dur), "-i", str(path), "-vn", "-c:a", "aac", str(seg)])
            return measure_loudness(seg)[0]
        return lufs(0.3, 2.0) - lufs(3.5, 2.0)

    assert abs(measure_loudness(mastered)[0] - (-14.0)) <= 1.0
    assert gap(mixed) - gap(mastered) <= 2.0  # mastering must not eat the separation


def test_mid_video_cards_render_at_their_time() -> None:
    from picturelock.burn_subtitles import parse_card

    canvas = fit_content(tiktok_canvas(), 1080, 1350)
    card = parse_card("¿Y qué más?@9.167+1.2")
    assert (card.text, card.start, card.seconds) == ("¿Y qué más?", 9.167, 1.2)
    ass = _srt_to_ass(SRT, canvas, hook="Hook", cards=[card])
    assert "Dialogue: 1,0:00:09.17,0:00:10.37,Hook" in ass
    assert "Dialogue: 1,0:00:00.00,0:00:02.00,Hook" in ass
    with pytest.raises(ValueError):
        parse_card("sin tiempo")


def test_mix_keeps_lead_in_and_tail_around_the_phrases(tmp_path: Path) -> None:
    """Regression: the timeline was built from phrase slots only, so an intro
    before the first phrase and an outro after the last one were dropped."""
    import json

    from picturelock.mix_audio import mix_audio

    video = tmp_path / "silent.mp4"
    _clip(video, 6)
    bundle = tmp_path / "vo"
    bundle.mkdir()
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "anoisesrc=d=1.5:c=pink:seed=2,volume=-20dB",
         str(bundle / "phrase-01.mp3")])
    (bundle / "manifest.json").write_text(json.dumps({"phrases": [{
        "id": 1, "start": 1.5, "end": 3.5, "audioFile": "phrase-01.mp3",
        "recordedDurationSeconds": 1.5, "text": "Hola barrio.",
    }]}), encoding="utf-8")

    out = mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4")

    assert abs(probe_duration(out) - 6.0) < 0.15
    first_cue = out.with_suffix(".srt").read_text(encoding="utf-8").splitlines()[1]
    assert first_cue.startswith("00:00:01,5")



def test_mix_survives_colour_tags_changing_mid_video(tmp_path: Path) -> None:
    """Regression (El cambiazo, 2026-10-07): trimmed.mp4 is a stream-copy concat,
    and a receipt card (PNG, colour tags "unknown") sat before gallery shots
    (tv/bt470bg). ffmpeg 8 re-initialised mix-audio's graph where the tags
    changed and the trims broke: the container read 63.3 s (the audio) while the
    VIDEO stream was 19.1 s. Measure the video stream's frames."""
    import json

    from picturelock.mix_audio import mix_audio

    untagged, tagged = tmp_path / "a.mp4", tmp_path / "b.mp4"
    for out, tags in ((untagged, []), (tagged, ["-color_range", "tv", "-colorspace", "bt470bg"])):
        run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=4",
             "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", *tags, str(out)])
    listing = tmp_path / "list.txt"
    listing.write_text(f"file '{untagged}'\nfile '{tagged}'\nfile '{untagged}'\n", encoding="utf-8")
    video = tmp_path / "trimmed.mp4"
    run([ffmpeg_bin(), "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(video)])

    bundle = tmp_path / "vo"
    bundle.mkdir()
    phrases = []
    for i in range(1, 11):
        name = f"phrase-{i:02d}.mp3"
        run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", f"anoisesrc=d=0.6:c=pink:seed={i},volume=-18dB",
             str(bundle / name)])
        phrases.append({"id": i, "start": float(i), "end": float(i + 1), "audioFile": name,
                        "recordedDurationSeconds": 0.6, "text": "Hola barrio."})
    (bundle / "manifest.json").write_text(json.dumps({"phrases": phrases}), encoding="utf-8")

    out = mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4")

    frames = run([ffprobe_bin(), "-v", "error", "-count_frames", "-select_streams", "v",
                  "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(out)]).stdout.strip()
    assert int(frames) == 360


def _two_phrase_bundle(tmp_path: Path, slots: list[tuple[float, float]]) -> Path:
    import json

    bundle = tmp_path / "vo"
    bundle.mkdir()
    phrases = []
    for k, (s, e) in enumerate(slots, start=1):
        run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i",
             f"anoisesrc=d=1.2:c=white:seed={k},highpass=f=3000,volume=-6dB", str(bundle / f"phrase-0{k}.mp3")])
        phrases.append({"id": k, "start": s, "end": e, "audioFile": f"phrase-0{k}.mp3",
                        "recordedDurationSeconds": 1.2, "text": f"Frase {k}."})
    (bundle / "manifest.json").write_text(json.dumps({"phrases": phrases}), encoding="utf-8")
    return bundle


def test_mix_keeps_the_gap_between_two_slots(tmp_path: Path) -> None:
    """Regression: only phrase slots (plus lead and tail) were kept, so the stretch between two
    slots vanished — where an insert lives (El Zapotillo, 2026-10-09)."""
    from picturelock.mix_audio import mix_audio

    video = tmp_path / "silent.mp4"
    _clip(video, 6)
    bundle = _two_phrase_bundle(tmp_path, [(0, 2), (4, 6)])
    out = mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4")
    assert abs(probe_duration(out) - 6.0) < 0.15
    cues = out.with_suffix(".srt").read_text(encoding="utf-8").split("\n\n")
    assert cues[1].splitlines()[1].startswith("00:00:04,0")  # phrase 2 still at 4 s


def test_insert_plays_its_own_audio_and_silences_the_bed(tmp_path: Path) -> None:
    from picturelock.mix_audio import Insert, mix_audio

    video = tmp_path / "silent.mp4"
    _clip(video, 6)
    bundle = _two_phrase_bundle(tmp_path, [(0, 2), (4, 6)])
    clip = tmp_path / "amlo.wav"   # the politician: a 2.5 kHz tone (clear of the bed's 440 band), quiet
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=2500:duration=2,volume=-30dB", str(clip)])
    music = tmp_path / "bed.mp3"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=7", str(music)])

    out = mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4",
                    music_path=music, music_below_voice=0.0,
                    inserts=[Insert(audio_path=clip, start=2.0, end=4.0)])

    assert abs(probe_duration(out) - 6.0) < 0.15
    inside, outside = _band_rms_db(out, 2.4, 1.2, freq=2500), _band_rms_db(out, 0.4, 0.8, freq=2500)
    assert inside > -30             # leveled up to the narration (it came in at -30 dB)
    assert inside > outside + 15    # and only inside its window (outside: the voice's noise leaking in)
    gated, under_voice = _band_rms_db(out, 2.5, 1.0), _band_rms_db(out, 0.4, 0.8)
    assert gated < under_voice - 20  # the bed is silent under the insert, not just ducked


def test_a_phrase_over_an_insert_is_refused(tmp_path: Path) -> None:
    from picturelock.mix_audio import Insert, mix_audio

    video = tmp_path / "silent.mp4"
    _clip(video, 6)
    bundle = _two_phrase_bundle(tmp_path, [(0, 3), (4, 6)])
    clip = tmp_path / "amlo.wav"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=1000:duration=2", str(clip)])
    with pytest.raises(RuntimeError, match="overlaps the insert"):
        mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4",
                  inserts=[Insert(audio_path=clip, start=2.0, end=4.0)])


def test_sfx_stem_is_not_ducked_under_the_voice(tmp_path: Path) -> None:
    """Regression: SFX inside the bed sat 20 LU under the voice and got ducked again on top."""
    from picturelock.mix_audio import mix_audio

    video = tmp_path / "silent.mp4"
    _clip(video, 6)
    bundle = _two_phrase_bundle(tmp_path, [(0, 3), (3, 6)])   # voice 0-1.2 and 3-4.2
    music = tmp_path / "bed.mp3"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=7", str(music)])
    sfx = tmp_path / "sfx.wav"   # a 1 kHz hit under the voice (0.2 s) and one alone (2.2 s)
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i",
         "sine=frequency=1000:duration=7,volume='between(t,0.2,0.8)+between(t,2.2,2.8)':eval=frame", str(sfx)])
    out = mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4",
                    music_path=music, sfx_path=sfx)
    under_voice, alone = _band_rms_db(out, 0.3, 0.4, freq=1000), _band_rms_db(out, 2.3, 0.4, freq=1000)
    assert abs(under_voice - alone) < 2.0   # the hit under speech is as loud as the one alone


def test_bed_comes_back_after_an_inserts_speech_ends(tmp_path: Path) -> None:
    """The closing reprise holds AMLO's picture for the outro: the bed must play there."""
    from picturelock.mix_audio import Insert, mix_audio

    video = tmp_path / "silent.mp4"
    _clip(video, 6)
    bundle = _two_phrase_bundle(tmp_path, [(0, 2)])
    clip = tmp_path / "amlo.wav"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=2500:duration=4,volume='lt(t,1)':eval=frame", str(clip)])
    music = tmp_path / "bed.mp3"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=7", str(music)])
    out = mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4",
                    music_path=music, music_below_voice=0.0,
                    inserts=[Insert(audio_path=clip, start=2.0, end=6.0, speech_end=3.0)])
    assert _band_rms_db(out, 2.3, 0.5) < _band_rms_db(out, 4.0, 1.0) - 20   # gated while it speaks
    assert _band_rms_db(out, 4.0, 1.0) > -40                                 # and back after


def test_a_meme_insert_ducks_the_bed_instead_of_silencing_it(tmp_path: Path) -> None:
    """Bernard 2026-11-16: under a meme («muy majadero») the music keeps playing, a little lower."""
    from picturelock.mix_audio import Insert, mix_audio

    video = tmp_path / "silent.mp4"
    _clip(video, 6)
    bundle = _two_phrase_bundle(tmp_path, [(0, 2)])          # voice 0-1.2 s, then the bed alone
    clip = tmp_path / "taddei.wav"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=2500:duration=2,volume=-30dB", str(clip)])
    music = tmp_path / "bed.mp3"
    run([ffmpeg_bin(), "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=7", str(music)])
    out = mix_audio(video_path=video, voiceover_dir=bundle, output_path=tmp_path / "mix.mp4",
                    music_path=music, music_below_voice=0.0,
                    inserts=[Insert(audio_path=clip, start=3.0, end=5.0, bed_db=-10.0)])
    free, under_meme = _band_rms_db(out, 1.9, 0.5), _band_rms_db(out, 3.2, 1.6)
    assert -12.0 < under_meme - free < -8.0                  # down 10 dB, never off
    assert _band_rms_db(out, 3.2, 1.6, freq=2500) > -30      # the meme itself still plays


def test_load_inserts_reads_bed_db_and_refuses_a_boost(tmp_path: Path) -> None:
    import json

    from picturelock.mix_audio import load_inserts

    (tmp_path / "a.wav").write_bytes(b"")
    path = tmp_path / "inserts.json"
    path.write_text(json.dumps([{"audio": "a.wav", "start": 1, "end": 2, "bed_db": -10},
                                {"audio": "a.wav", "start": 3, "end": 4}]))
    assert [i.bed_db for i in load_inserts(path)] == [-10.0, None]
    path.write_text(json.dumps([{"audio": "a.wav", "start": 1, "end": 2, "bed_db": 3}]))
    with pytest.raises(RuntimeError, match="below 0 dB"):
        load_inserts(path)


def test_inserts_share_the_voice_ceiling() -> None:
    """agua-cdmx v4 (2026-11-17): two leveled inserts peaked at -0.4 dBFS and held the linear
    master at -18.2 LUFS. With --voice-ceiling the insert gets the same peak limiter."""
    from picturelock.mix_audio import insert_level_chain

    assert insert_level_chain(3.5) == "volume=3.5dB"
    chain = insert_level_chain(3.5, -6)
    assert chain.startswith("volume=3.5dB,alimiter=limit=0.5012")
    assert "level=disabled" in chain
