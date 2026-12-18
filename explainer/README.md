# Active single-story 20-second explainer

Run `python main.py` for a local non-publishing preview. The production Actions
workflow uses the same renderer with source-date and publisher validation.
The 20-second narration is fitted using pitch-preserving FFmpeg tempo adjustment
within a bounded range, never cutting off words. If fresh facts or a reasonable
narration are unavailable, it fails without publishing.

Photo-first: strict licensed-image selection, then clearly labeled
source-derived original graphics if no photo qualifies. A 1080x1920 H.264/AAC
MP4 is verified by ffprobe, including duration, before publication.

The older historical prototype commands in the development notes below are not
the active production flow.

---

# One-news explainer — Phase 1 preview

Separate, non-publishing prototype. The main daily-news workflow, two-story video,
OAuth, tokens, and upload schedules are not modified.

**Input:** existing `data/news_data.json` (one chosen story), or an explicitly
historical ISRO demo. The automatic script is rule-based and source-grounded;
it does not use an LLM, claim verification, invent facts, or pad insufficient
feeds. It rejects headline-only or short details; obtaining more source material
and editorial review will be part of integration.

**Output:** hook, reveal, explanation and ending with a stronger male Hindi
opening profile; MP3, actual TTS word timings, and SRT. 30–45 seconds is a target,
not a guarantee. An out-of-range duration is reported, never silently padded.

The revised preview also provides a conversational, editorially written historical
sample (`--natural-demo`), which preserves the source facts and avoids forcing
unnatural pitch changes. It is not the automatically generated script. The automatic
narrator uses the adjusted voice profiles as well. An optional comparison uses another
Hindi male voice only if the Edge service lists one.

## Run on a machine with FFmpeg and Internet
```powershell
python -m pip install -r explainer/requirements.txt
python explainer/phase1.py --demo
```

Script only (no external speech service):
```powershell
python explainer/phase1.py --demo --script-only
```

Use a story from existing input:
```powershell
python explainer/phase1.py --input data/news_data.json --story-index 1
```

Results in `output/explainer_preview/`: script.json, script.txt, narration.mp3,
word_timings.json, captions.srt. No publishing. Edge TTS uses an online,
unofficial service without a required API key; availability and sound quality
must be verified. Review source and audio before use.

Phase 2: render the corresponding licensed photo with zoom/pan, word highlights,
music and opening impact effects, then review one complete preview.


## Phase 2 visual preview
On the preview branch only:
```sh
python -m pip install Pillow==11.3.0 numpy==2.2.6
python explainer/phase1.py --natural-demo
python -m explainer.phase2 --demo
```
FFmpeg and Noto Sans/Noto Sans Devanagari (or Windows Hindi fonts) are required.
The preview will download the historical ISRO lander photo and rover illustration
from the listed Wikimedia/ISRO sources, preserving attribution in video and
attribution.json. Commons describes the license as GODL-India, but has not yet
reviewed the listed images; editorial license review is required before publication.
If no rover source is available, the lander photo is retained with its correct credit.
The result includes six source-aligned scenes, real audio timing, animated crop/pan,
word highlights, original synthesized background and sound cues. It never uploads.

### Cinematic visual style

The cinematic renderer is the default: full-bleed source photography, a soft
navy gradient into oversized editorial type, cut-specific zoom and pan,
subtle technical illustration motion, in-line amber word highlights,
and on-screen attribution. It is source-photo-based, not generative video.

Use `--style classic` if you want the earlier card-based template. For
already-reviewed local images, supply `--photo`, optionally `--rover`,
and `--attribution-file` (the previous attribution.json). The preview
workflow stays non-publishing; review images and narration before upload.

## Live single-news integration

Preview the actual RSS/image pipeline (not the historical Chandrayaan demo):
```sh
python -m pip install -r requirements.txt -r explainer/requirements.txt numpy==2.2.6
python fetch_news.py --explainer
python -m explainer.integrated
```
The selector accepts **exactly one** recent unseen story with adequate RSS
details and an image passing the existing Commons metadata checks.
Short or headline-only feeds are skipped rather than padded. No history
record is added merely for generating a preview. The new renderer takes the
same selected file and original attribution, uses real Hindi TTS word timing,
renders 1080x1920 H.264/AAC, and verifies duration and streams with FFprobe.
The target is 30–45 seconds; the preview rejects narration outside 18–60s.
No uploader or OAuth credential is called. The published two-story workflow
is unchanged during integration testing.

Actions → **One-news cinematic explainer (live preview)** produces the
`cinematic-live-news-review` artifact, containing video, script, audio,
captions, source and credit report, preview frames and metadata. Actual
RSS availability, image relevance, reuse terms and voice-service availability
must be confirmed; the selected image is not visual verification of an event.
The script is rule-based and must be reviewed for source accuracy and naturalness
before enabling public scheduled uploads.



### Exact 30-second preview
The live preview tries up to eight fresh, eligible stories for a strict licensed
source-photo match. If all fail, it renders a plainly labeled original text
graphic from the selected RSS story instead of borrowing an unrelated photo.
No requirement for freshness or adequate source details is bypassed. The preview
fits the voiceover with a bounded, pitch-preserving FFmpeg tempo change, updates
word and scene timings together, and checks the final 30-second H.264/AAC file.
If it cannot fit naturally, the preview fails closed. The workflow can then build
a clearly historical, source-backed Chandrayaan-3 sample. Neither mode publishes.
