"""One real-news explainer, using the existing validated RSS/image input.
No uploader, no OAuth access, and no published-history writes.
"""
import argparse
import asyncio
import json
import shutil
import subprocess
from pathlib import Path
from PIL import Image

from explainer.phase1 import make_script, render_voiceover, VOICE, write_json, captions_srt
from explainer.short_script import make_20s_script, TARGET_SECONDS
from urllib.parse import urlsplit
from datetime import datetime, timezone
from explainer.phase2 import scenes_for, caption_groups, render_video, W, H, FPS
from explainer.cinematic import CinematicRenderer

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_IMAGE_FIELDS = (
    "image", "image_page_url", "image_author", "image_license", "image_attribution",
    "image_relevance_evidence", "image_source_url",
)


def validate_story(data, root=ROOT):
    stories = data.get("news", [])
    if len(stories) != 1:
        raise ValueError("Explainer requires exactly one fresh selected news story.")
    story = stories[0]
    if story.get("visual_type") == "original_graphic":
        if story.get("image"):
            raise ValueError("An original graphic cannot masquerade as a photo.")
        if not str(story.get("source_url", "")).startswith(("https://", "http://")):
            raise ValueError("Missing news source URL")
        return story, None, make_script(story)
    for key in REQUIRED_IMAGE_FIELDS:
        if not story.get(key):
            raise ValueError(f"Missing selected-image information: {key}")
    for key in ("source_url", "image_page_url", "image_source_url"):
        if not str(story.get(key, "")).startswith(("https://", "http://")):
            raise ValueError(f"Missing or invalid source URL: {key}")
    photo = (root / story["image"]).resolve()
    if not photo.is_relative_to((root / "output" / "news_images").resolve()):
        raise ValueError("Expected image selected by the news fetcher under output/news_images.")
    with Image.open(photo) as im:
        im.verify()
    script = make_script(story)
    return story, photo, script


def generate_metadata(root, story):
    from fetch_news import build_youtube_metadata, format_short_title
    metadata = build_youtube_metadata([story])
    metadata["title"] = format_short_title(story["headline"], suffix=" #Shorts")
    return metadata


def verify_video(path, duration):
    result = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                             "format=duration:stream=codec_type,codec_name,width,height",
                             "-of", "json", str(path)], check=True, capture_output=True, text=True)
    info = json.loads(result.stdout)
    video = next(x for x in info["streams"] if x["codec_type"] == "video")
    audio = next(x for x in info["streams"] if x["codec_type"] == "audio")
    if (video["width"], video["height"], video["codec_name"], audio["codec_name"]) != (W,H,"h264","aac"):
        raise RuntimeError("Unexpected output video/audio format")
    if abs(float(info["format"]["duration"]) - duration) > 1 / FPS + .001:
        raise RuntimeError("Video duration does not match narration")
    return info


TARGET_DURATION = float(TARGET_SECONDS)


def fit_narration(timing, output):
    # Preserve all spoken words and sync the original boundaries to the new tempo.
    # Avoid time-stretching altogether when duration is already close to 20s.
    raw = timing["duration_seconds"]
    target = TARGET_DURATION - .25
    speed = raw / target
    if not .72 <= speed <= 1.45:
        raise RuntimeError(f"Narration {raw:.1f}s cannot fit {TARGET_DURATION:.0f}s at a natural tempo; choose another story.")
    skip_tempo = abs(speed - 1.0) <= 0.03
    applied_speed = 1.0 if skip_tempo else speed
    audio_filter = (
        f"aresample=48000,apad,atrim=duration={TARGET_DURATION}"
        if skip_tempo
        else f"aresample=48000,atempo={applied_speed:.8f},apad,atrim=duration={TARGET_DURATION}"
    )
    source = output / "narration.mp3"
    temp = output / "narration_fitted.mp3"
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(source), "-af", audio_filter,
                    "-t", str(TARGET_DURATION), "-c:a", "libmp3lame", "-b:a", "192k", str(temp)], check=True)
    temp.replace(source)
    for section in timing["sections"] + timing["words"]:
        for key in ("start", "end"):
            section[key] = round(min(TARGET_DURATION, section[key] / applied_speed), 3)
    timing.update(duration_seconds=TARGET_DURATION, target_seconds=[TARGET_SECONDS, TARGET_SECONDS], within_target=True,
                  raw_duration_seconds=raw, tempo_factor=applied_speed)
    write_json(output / "word_timings.json", timing)
    (output / "captions.srt").write_text(captions_srt(timing["words"]), encoding="utf-8")
    return timing


def check_publish_story(story):
    from fetch_news import parse_date, MAX_AGE_HOURS
    stamp = parse_date(story.get("published", ""))
    age = datetime.now(timezone.utc).timestamp() - stamp
    if not stamp or not 0 <= age <= MAX_AGE_HOURS * 3600:
        raise ValueError("Only recent source-dated news can be published automatically")
    url = urlsplit(story.get("source_url", ""))
    host = url.hostname or ""
    domains = {"Dainik Jagran": "jagran.com", "NDTV Hindi": "ndtv.in", "Live Hindustan": "livehindustan.com"}
    domain = domains.get(story.get("publisher"))
    if not domain or not (host == domain or host.endswith("." + domain)):
        raise ValueError("Source does not match an approved news publisher")
    if url.scheme not in {"http", "https"}:
        raise ValueError("Invalid source URL")


def run(input_path, output, *, speech=None, publish_ready=False):
    # Do not leave stale video or narration in a failed generation directory.
    output.mkdir(parents=True, exist_ok=True)
    for p in output.iterdir():
        if p.is_file() and p.name in {"explainer_preview.mp4", "narration.mp3", "word_timings.json", "captions.srt",
                                      "script.json","script.txt","attribution.json","youtube_metadata.json","build_report.json"}:
            p.unlink()
        elif p.is_file() and p.name.startswith("scene_") and p.suffix == ".jpg":
            p.unlink()
    story, photo, script = validate_story(json.loads(input_path.read_text(encoding="utf-8")))
    if publish_ready:
        check_publish_story(story)
    script = make_20s_script(story)
    kwargs = {"speech": speech} if speech is not None else {}
    timing = asyncio.run(render_voiceover(script, output, VOICE, **kwargs))
    timing = fit_narration(timing, output)
    duration = timing["duration_seconds"]
    script["target_seconds"] = [TARGET_SECONDS, TARGET_SECONDS]
    write_json(output / "script.json", script)
    (output / "script.txt").write_text("\n\n".join(s["text"] for s in script["sections"])+"\n",encoding="utf-8")
    scenes = scenes_for(script,timing,False)
    renderer = CinematicRenderer(script,timing,{"lander":photo} if photo else {},False,scenes,caption_groups(timing["words"]))
    for i,(start,*_) in enumerate(scenes,1):
        renderer.frame(min(duration-.1,start+.7)).save(output/f"scene_{i:02}.jpg",quality=90)
    video_path = output / "explainer_preview.mp4"
    render_video(renderer,output/"narration.mp3",video_path)
    video_info = verify_video(video_path,duration)
    write_json(output/"youtube_metadata.json",generate_metadata(ROOT,story))
    write_json(output/"attribution.json",{"article":story["source_url"],"publisher":story["publisher"],
        "photo": {key:story.get(key) for key in story if key.startswith("image_")},
        "photo_treatment":"Crop, pan and cool color grade; verify original scene and license before publication." if photo else "Original source-facts graphic; not a photograph.",
        "music":"Original synthesized ambient bed. Review narration, photo and script before any upload."})
    write_json(output/"build_report.json",{"mode":"production_20s" if publish_ready else "live_news_preview","publish_allowed":publish_ready,
        "duration":duration,"target_duration":[TARGET_SECONDS,TARGET_SECONDS],"visual_type":story.get("visual_type","licensed_photo"),"within_target":timing["within_target"],
        "scenes":scenes,"video":video_info})
    print(f"One-news cinematic preview created: {video_path} ({duration:.2f}s)")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path,default=ROOT/"data"/"news_data.json")
    p.add_argument("--output",type=Path,default=ROOT/"output"/"explainer_live_preview")
    p.add_argument("--publish-ready",action="store_true",help="Validate source age and publisher for scheduled publishing.")
    args=p.parse_args()
    run(args.input,args.output,publish_ready=args.publish_ready)

if __name__=="__main__":
    main()

