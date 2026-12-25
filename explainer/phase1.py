"""Source-grounded one-news narration preview. Never uploads to social media."""
import argparse
import array
import asyncio
import base64
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "output" / "explainer_preview"
VOICE = "hi-IN-MadhurNeural"
DEFAULT_ELEVENLABS_VOICE_ID = "pNInz6obpgDQGcFmaJgB"
TICKS_PER_SECOND = 10_000_000
SAMPLE_RATE = 24000
GAP_MS = 140
SECTION_GAPS_MS = {"hook": 180, "reveal": 130, "explanation": 160}
FADE_MS = 10
TRIM_TRAILING_SILENCE = "areverse,silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.04,areverse"
TARGET_SECONDS = (30, 45)
PROFILES = {
    "hook": {"rate": "+0%", "pitch": "+0Hz", "volume": "+2%"},
    "reveal": {"rate": "+0%", "pitch": "+0Hz", "volume": "+0%"},
    "explanation": {"rate": "+1%", "pitch": "-1Hz", "volume": "+0%"},
    "ending": {"rate": "-2%", "pitch": "+0Hz", "volume": "+0%"},
}
VOICE_MASTER_FILTER = (
    "aresample=48000,"
    "highpass=f=85,"
    "equalizer=f=170:t=q:w=1.2:g=2.5,"
    "equalizer=f=3200:t=q:w=1.4:g=1.5,"
    "equalizer=f=6500:t=q:w=1.5:g=-2.5,"
    "acompressor=threshold=-18dB:ratio=2.5:attack=15:release=140:makeup=2,"
    "alimiter=limit=0.95:latency=1"
)
SPOKEN_ABBREVIATIONS = {
    "UP": "यूपी",
    "MP": "एमपी",
    "HP": "एचपी",
    "UK": "यूके",
    "US": "यूएस",
    "IMD": "आईएमडी",
    "ISRO": "इसरो",
    "AI": "एआई",
    "RBI": "आरबीआई",
    "GST": "जीएसटी",
    "SC": "सुप्रीम कोर्ट",
    "CM": "सीएम",
    "PM": "पीएम",
}


def prepare_tts_text(value):
    """Normalize punctuation and news abbreviations for clear Hindi TTS speech."""
    text = " ".join(str(value or "").split()).strip()
    text = re.sub(r"\s*[|—–]\s*", ", ", text)
    text = re.sub(r"(?<=[A-Za-z])-(?=[\u0900-\u097f])|(?<=[\u0900-\u097f])-(?=[A-Za-z])", " ", text)
    text = re.sub(r"\b(\d+(?:[.,]\d+)?)\s*(?:KM|km)\b", r"\1 किलोमीटर", text)
    for abbr, spoken in SPOKEN_ABBREVIATIONS.items():
        text = re.sub(rf"\b{re.escape(abbr)}\b", spoken, text)
    return " ".join(text.split()).strip()


def _apply_edge_fades(pcm_bytes, sample_rate=SAMPLE_RATE, fade_ms=FADE_MS):
    """Apply short edge fades to prevent hard splices between synthesized segments."""
    samples = array.array("h")
    samples.frombytes(pcm_bytes)
    fade_samples = min(len(samples) // 2, sample_rate * fade_ms // 1000)
    if fade_samples > 0:
        for idx in range(fade_samples):
            gain = idx / fade_samples
            samples[idx] = round(samples[idx] * gain)
            samples[-1 - idx] = round(samples[-1 - idx] * gain)
    return samples.tobytes()


def clean(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]*>", " ", value)
    value = re.sub(r"https?://\S+", "", value)
    return " ".join(value.split()).strip()


def select_hook(headline, category, detail):
    """Choose a question about what the source actually discusses."""
    text = f"{headline} {category} {detail}".casefold()
    # Distressing news should not get sensational or upbeat hooks.
    if re.search(r"मौत|मृत्यु|हादस|एक्सीडेंट|दुर्घटना|हमला|हत्या|घायल|आपदा|भूकंप|बाढ़|आतंक|बलात्कार|यौन हिंसा|आत्महत्या|गिरफ्तार|आरोप|अपहरण|शोक", text):
        return "क्या हुआ, और अभी तक क्या जानकारी सामने आई है?", True
    if re.search(r"एक्सप्रेसवे|हाईवे|मेट्रो|बुलेट ट्रेन|रेलवे|रेलमार्ग", text):
        return "इस परिवहन परियोजना में कितना काम हुआ है, और आगे क्या होगा?", False
    if re.search(r"चंद्रयान|अंतरिक्ष|उपग्रह|इसरो|मिशन", text):
        if "चंद्रयान" in text:
            return ("भारत ने चंद्रयान-3 को चाँद पर क्यों भेजा?" if "चंद्रयान-3" in text
                    else "चंद्रयान मिशन को भेजने का उद्देश्य क्या था?"), False
        return "इस अंतरिक्ष मिशन का असली उद्देश्य क्या है?", False
    if re.search(r"परीक्षा|भर्ती|अभ्यर्थ|प्रवेश|रिजल्ट|शिक्षा", text):
        return "इस अपडेट के बारे में छात्रों को क्या जानना जरूरी है?", False
    if re.search(r"कोर्ट|अदालत|न्यायालय|सुनवाई|याचिका", text):
        return "अदालत से जुड़ी इस खबर में आखिर क्या सामने आया?", False
    if re.search(r"क्रिकेट|मैच|खेल|टूर्नामेंट", text):
        return "इस खेल की खबर में सबसे अहम बात क्या है?", False
    if re.search(r"तकनीक|टेक्नोलॉजी|आर्टिफिशियल इंटेलिजेंस|\bai\b", text):
        return "इस तकनीकी अपडेट में आखिर नया क्या है?", False
    if re.search(r"बजट|महंगाई|अर्थव्यवस्था|रोजगार", text):
        return "आर्थिक मोर्चे पर क्या नई जानकारी सामने आई है?", False
    if re.search(r"मौसम|बारिश|तापमान|शीतलहर", text):
        return "मौसम को लेकर क्या नई जानकारी सामने आई है?", False
    if re.search(r"सरकार|योजना|नीति|मंत्रालय", text):
        return "इस सरकारी अपडेट में सबसे जरूरी जानकारी क्या है?", False
    # A short, source-derived topic is better than an unsupported sensational claim.
    topic = re.split(r"[:：|–—]", headline, maxsplit=1)[0].strip()
    if topic != headline and 1 <= len(topic.split()) <= 7 and len(topic) <= 55:
        return f"{topic} से जुड़ी इस खबर में क्या नया है?", False
    return "आखिर इस खबर में सबसे महत्वपूर्ण जानकारी क्या है?", False


def split_sentences(detail):
    return [x.strip() for x in re.split(r"(?<=[।!?])\s+|(?<=\.)\s+(?=[A-Z\u0900-\u097f])", detail) if x.strip()]


def make_script(story, demo=False):
    fields = {key: clean(story.get(key)) for key in
              ("headline", "detail", "publisher", "category")}
    source_url = str(story.get("source_url", "")).strip()
    if not all(fields[k] for k in ("headline", "detail", "publisher")) or not source_url.startswith(("https://", "http://")):
        raise ValueError("A headline, substantive detail, publisher and source URL are required.")
    headline, detail = fields["headline"], fields["detail"]
    if headline == detail:
        raise ValueError("Headline-only feed. Need source details; do not invent an explanation.")
    # Select whole sentences only. Exclude repeated headline; no factual claim is inferred.
    sentences = split_sentences(detail)
    picked = []
    words = 0
    for sentence in sentences:
        if sentence.rstrip("।.!?") == headline.rstrip("।.!?"):
            continue
        count = len(sentence.split())
        if count > 82:
            continue
        if words + count > 82:
            break
        picked.append(sentence)
        words += count
    if words < 25:
        raise ValueError("Insufficient source details (minimum 25 words). Need the full source before narration.")
    facts = " ".join(picked)
    hook, sensitive = select_hook(headline, fields["category"], facts)
    reveal = headline.rstrip("।.!?") + "।"
    # Preserve facts and qualifiers from RSS. The publisher prefix is pronounced
    # naturally in Hindi rather than reading transliterated English names.
    spoken_publisher = {"Dainik Jagran": "दैनिक जागरण", "Live Hindustan": "लाइव हिंदुस्तान",
                        "NDTV Hindi": "एनडीटीवी हिंदी"}.get(fields["publisher"], fields["publisher"])
    ending = ("इस घटना के बारे में आगे की पुष्टि के लिए विश्वसनीय स्रोतों को देखें।" if sensitive
              else "इस खबर के बारे में आप और क्या जानना चाहेंगे?")
    sections = [
        {"role": "hook", "text": hook},
        {"role": "reveal", "text": reveal},
        {"role": "explanation", "text": f"{spoken_publisher} के अनुसार, {facts}"},
        {"role": "ending", "text": ending},
    ]
    for section in sections:
        section["voice_profile"] = dict(PROFILES[section["role"]])
    if sensitive:
        sections[0]["voice_profile"] = dict(PROFILES["reveal"])
        sections[-1]["voice_profile"] = dict(PROFILES["reveal"])
    return {
        "schema_version": 1,
        "mode": "historical_demo" if demo else "source_grounded_preview",
        "publish_allowed": False,
        "story": {"headline": headline, "category": fields["category"], "publisher": fields["publisher"],
                  "source_url": source_url, "visual_type": story.get("visual_type", "licensed_photo"),
                  "image": story.get("image"),
                  "image_attribution": story.get("image_attribution"), "image_license": story.get("image_license"),
                  "image_author": story.get("image_author"), "image_page_url": story.get("image_page_url")},
        "sections": sections,
        "sensitive": sensitive,
        "script": " ".join(s["text"] for s in sections),
        "target_seconds": list(TARGET_SECONDS),
        "estimated_words": sum(len(s["text"].split()) for s in sections),
    }


def natural_demo():
    """Hand-edited historical demo to assess natural narration, not auto-generated news."""
    story = json.loads((ROOT / "explainer" / "demo_news.json").read_text(encoding="utf-8"))["news"][0]
    script = make_script(story, demo=True)
    narration = [
        "भारत ने चंद्रयान तीन को चाँद पर आखिर क्यों भेजा?",
        "सिर्फ चाँद पर उतरना ही मकसद नहीं था। इसरो ने इस मिशन के तीन लक्ष्य रखे थे।",
        "पहला, चाँद की सतह पर सुरक्षित तरीके से उतरना। दूसरा, वहाँ रोवर चलाना। और तीसरा, चाँद पर वैज्ञानिक प्रयोग करना। रोवर के उपकरणों से वहाँ मौजूद पदार्थों की रासायनिक बनावट का अध्ययन करना भी इस मिशन का हिस्सा था।",
        "आप चंद्रयान के बारे में और क्या जानना चाहेंगे?",
    ]
    for section, spoken in zip(script["sections"], narration):
        section["text"] = spoken
    script["script"] = " ".join(narration)
    script["estimated_words"] = sum(len(text.split()) for text in narration)
    script["mode"] = "editorial_natural_voice_demo"
    return script


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def alignment_to_words(alignment):
    """Convert ElevenLabs character-level alignment arrays into word timing entries."""
    if not alignment:
        return []
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []
    words = []
    current = []
    w_start = None
    w_end = 0.0
    for ch, st, en in zip(chars, starts, ends):
        if str(ch).isspace():
            if current:
                words.append({"text": "".join(current), "start": float(w_start), "end": float(w_end)})
                current = []
                w_start = None
        else:
            if w_start is None:
                w_start = st
            w_end = en
            current.append(ch)
    if current and w_start is not None:
        words.append({"text": "".join(current), "start": float(w_start), "end": float(w_end)})
    return words


def synthesize_elevenlabs(text, path, api_key=None, voice_id=None):
    """Synthesize natural speech via ElevenLabs with-timestamps API when configured."""
    key = (api_key or os.environ.get("ELEVENLABS_API_KEY", "")).strip()
    if not key:
        return None
    vid = (voice_id or os.environ.get("ELEVENLABS_VOICE_ID", "")).strip() or DEFAULT_ELEVENLABS_VOICE_ID
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128"
    payload = json.dumps({
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.45, "similarity_boost": 0.78},
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "xi-api-key": key,
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    audio_b64 = body.get("audio_base64")
    timings = alignment_to_words(body.get("normalized_alignment") or body.get("alignment"))
    if not audio_b64 or not timings:
        raise RuntimeError("ElevenLabs response missing audio or word alignments.")
    path.write_bytes(base64.b64decode(audio_b64))
    return timings


async def synthesize(text, profile, voice, path):
    if os.environ.get("ELEVENLABS_API_KEY", "").strip():
        try:
            timings = await asyncio.to_thread(synthesize_elevenlabs, text, path)
            if timings:
                return timings
        except (OSError, ValueError, RuntimeError, urllib.error.URLError) as exc:
            print(f"ElevenLabs TTS unavailable ({exc}); falling back to edge-tts.")
    import edge_tts
    client = edge_tts.Communicate(text, voice, boundary="WordBoundary", **profile)
    timings = []
    with path.open("wb") as audio_file:
        async for chunk in client.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / TICKS_PER_SECOND
                end = (chunk["offset"] + chunk["duration"]) / TICKS_PER_SECOND
                timings.append({"text": chunk["text"], "start": start, "end": end})
    if path.stat().st_size < 1000 or not timings:
        raise RuntimeError("TTS returned no usable audio or word timings.")
    return timings


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)], check=True)


def timestamp(seconds):
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def captions_srt(words):
    cues, group = [], []
    for word in words:
        if group and (len(group) >= 5 or word["role"] != group[-1]["role"] or
                      word["start"] - group[-1]["end"] > .55 or word["end"] - group[0]["start"] > 2.8):
            cues.append(group)
            group = []
        group.append(word)
    if group:
        cues.append(group)
    lines = []
    for i, cue in enumerate(cues, 1):
        lines += [str(i), f"{timestamp(cue[0]['start'])} --> {timestamp(cue[-1]['end'])}",
                  " ".join(w["text"] for w in cue), ""]
    return "\n".join(lines)


def _split_continuous_timings(section_texts, words, total_duration):
    """Map single-pass TTS word timings onto the four script sections sequentially."""
    counts = [max(1, len(text.split())) for text in section_texts]
    total_expected = sum(counts)
    total_actual = len(words)
    if total_actual < len(section_texts):
        return None
    sections_words = []
    cursor = 0
    for idx, count in enumerate(counts):
        if idx == len(counts) - 1:
            end_idx = total_actual
        else:
            share = count if total_expected == total_actual else round(total_actual * count / total_expected)
            remaining_sections = len(counts) - idx - 1
            end_idx = max(cursor + 1, min(total_actual - remaining_sections, cursor + share))
        sections_words.append(words[cursor:end_idx])
        cursor = end_idx
    section_spans = []
    for idx, chunk in enumerate(sections_words):
        start = 0.0 if idx == 0 else round(chunk[0]["start"], 3)
        end = round(total_duration if idx == len(sections_words) - 1 else sections_words[idx + 1][0]["start"], 3)
        section_spans.append((start, max(start + 0.1, end), chunk))
    return section_spans


async def _render_continuous(script, tmp, voice, speech):
    section_texts = [prepare_tts_text(s["text"]) for s in script["sections"]]
    full_text = " ".join(section_texts)
    mp3, wav = tmp / "continuous.mp3", tmp / "continuous.wav"
    words = await speech(full_text, script["sections"][1]["voice_profile"], voice, mp3)
    ffmpeg("-i", mp3, "-af", TRIM_TRAILING_SILENCE, "-ac", "1", "-ar", SAMPLE_RATE, "-c:a", "pcm_s16le", wav)
    with wave.open(str(wav), "rb") as source:
        frames = source.getnframes()
        if frames <= SAMPLE_RATE // 10:
            raise RuntimeError("Empty audio for continuous narration")
        pcm = _apply_edge_fades(source.readframes(frames))
    total_duration = frames / SAMPLE_RATE
    spans = _split_continuous_timings(section_texts, words, total_duration)
    if not spans:
        return None
    audio_path = tmp / "joined.wav"
    with wave.open(str(audio_path), "wb") as joined:
        joined.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        joined.writeframes(pcm)
    all_words, sections = [], []
    for section, (start, end, chunk) in zip(script["sections"], spans):
        sections.append({"role": section["role"], "start": start, "end": end})
        for word in chunk:
            w_start = min(total_duration, max(0.0, word["start"]))
            w_end = min(total_duration, max(w_start, word["end"]))
            if w_end > w_start:
                all_words.append({"text": word["text"], "role": section["role"],
                                  "start": round(w_start, 3), "end": round(w_end, 3)})
    return audio_path, total_duration, sections, all_words


async def render_voiceover(script, output, voice, speech=synthesize):
    """Render narration (single-pass for real TTS, segmented for custom/mock voices)."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("FFmpeg is required for the voiceover preview.")
    with tempfile.TemporaryDirectory(prefix="explainer-") as directory:
        tmp = Path(directory)
        continuous = await _render_continuous(script, tmp, voice, speech) if speech is synthesize else None
        if continuous is not None:
            audio_path, raw_duration, sections, all_words = continuous
            duration = round(raw_duration, 3)
        else:
            all_words, sections = [], []
            total_frames = 0
            audio_path = tmp / "joined.wav"
            with wave.open(str(audio_path), "wb") as joined:
                joined.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
                for i, section in enumerate(script["sections"]):
                    mp3, wav = tmp / f"{i}.mp3", tmp / f"{i}.wav"
                    spoken_text = prepare_tts_text(section["text"])
                    words = await speech(spoken_text, section["voice_profile"], voice, mp3)
                    ffmpeg("-i", mp3, "-af", TRIM_TRAILING_SILENCE, "-ac", "1", "-ar", SAMPLE_RATE, "-c:a", "pcm_s16le", wav)
                    start = total_frames / SAMPLE_RATE
                    with wave.open(str(wav), "rb") as source:
                        frames = source.getnframes()
                        if frames <= SAMPLE_RATE // 10:
                            raise RuntimeError(f"Empty audio for {section['role']}")
                        joined.writeframes(_apply_edge_fades(source.readframes(frames)))
                    total_frames += frames
                    end = total_frames / SAMPLE_RATE
                    for word in words:
                        word_start = min(end, start + max(0, word["start"]))
                        word_end = min(end, start + max(word["start"], word["end"]))
                        if word_end > word_start:
                            all_words.append({"text": word["text"], "role": section["role"],
                                              "start": round(word_start, 3), "end": round(word_end, 3)})
                    sections.append({"role": section["role"], "start": round(start, 3), "end": round(end, 3)})
                    if i < len(script["sections"]) - 1:
                        gap_ms = SECTION_GAPS_MS.get(section["role"], GAP_MS)
                        gap_frames = SAMPLE_RATE * gap_ms // 1000
                        joined.writeframes(b"\0\0" * gap_frames)
                        total_frames += gap_frames
            duration = round(total_frames / SAMPLE_RATE, 3)
        if not all_words:
            raise RuntimeError("No word timing metadata; captions cannot be synchronized.")
        # Warm vocal EQ, gentle compression, and de-essing reduce synthetic TTS harshness.
        mp3_out = tmp / "narration.mp3"
        ffmpeg("-i", audio_path, "-af", VOICE_MASTER_FILTER, "-c:a", "libmp3lame", "-b:a", "192k", mp3_out)
        shutil.copyfile(mp3_out, output / "narration.mp3")
    report = {"voice": voice, "duration_seconds": duration, "target_seconds": list(TARGET_SECONDS),
              "within_target": TARGET_SECONDS[0] <= duration <= TARGET_SECONDS[1],
              "sections": sections, "words": all_words}
    write_json(output / "word_timings.json", report)
    (output / "captions.srt").write_text(captions_srt(all_words), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data" / "news_data.json")
    parser.add_argument("--story-index", type=int, default=1)
    parser.add_argument("--demo", action="store_true", help="Use the bundled historical, non-publishable sample.")
    parser.add_argument("--natural-demo", action="store_true", help="Use a conversational, editorially prepared historical sample for voice testing.")
    parser.add_argument("--script-only", action="store_true")
    parser.add_argument("--voice", default=VOICE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.natural_demo:
        script = natural_demo()
    else:
        input_path = ROOT / "explainer" / "demo_news.json" if args.demo else args.input
        stories = json.loads(input_path.read_text(encoding="utf-8"))["news"]
        if not 1 <= args.story_index <= len(stories):
            parser.error("story-index is outside the input news list")
        script = make_script(stories[args.story_index - 1], demo=args.demo)
    args.output.mkdir(parents=True, exist_ok=True)
    # Remove stale generated audio first so a failed trial never appears successful.
    for name in ("narration.mp3", "word_timings.json", "captions.srt"):
        (args.output / name).unlink(missing_ok=True)
    write_json(args.output / "script.json", script)
    (args.output / "script.txt").write_text("\n\n".join(s["text"] for s in script["sections"]) + "\n", encoding="utf-8")
    print(f"Source-grounded script: {script['estimated_words']} words")
    if not args.script_only:
        report = asyncio.run(render_voiceover(script, args.output, args.voice))
        print(f"Voiceover: {report['duration_seconds']}s; desired 30–45s: {report['within_target']}")
    print("Preview only. No upload or production history changes.")


if __name__ == "__main__":
    main()

