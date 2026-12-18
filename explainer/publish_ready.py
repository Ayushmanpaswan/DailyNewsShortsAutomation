"""Stage verified 20-second news media for existing uploaders; record publication only after success."""
import argparse
import json
import shutil
from pathlib import Path
from explainer.integrated import check_publish_story, verify_video, TARGET_DURATION
from fetch_news import BASE_DIR, OUTPUT_FILE, VIDEO_FILE, SEO_FILE, HISTORY_FILE, MAX_HISTORY, load_history, normalize_headline, save_json_atomically

PREVIEW_DIR = BASE_DIR / "output" / "explainer_publish"

def stage():
    data = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
    stories = data.get("news", [])
    if len(stories) != 1:
        raise ValueError("Exactly one fresh source story is required")
    check_publish_story(stories[0])
    report = json.loads((PREVIEW_DIR / "build_report.json").read_text(encoding="utf-8"))
    if report.get("mode") != "production_20s" or report.get("publish_allowed") is not True or report.get("duration") != TARGET_DURATION:
        raise RuntimeError("Refusing to publish unverified or preview-only generation")
    video = PREVIEW_DIR / "explainer_preview.mp4"
    verify_video(video, TARGET_DURATION)
    metadata = json.loads((PREVIEW_DIR / "youtube_metadata.json").read_text(encoding="utf-8"))
    if not metadata.get("image_credits") or not metadata.get("title") or not metadata.get("description"):
        raise ValueError("Missing title, description, or visual attribution")
    shutil.copyfile(video, VIDEO_FILE)
    save_json_atomically(SEO_FILE, metadata)
    print(f"Validated {TARGET_DURATION:.0f}-second MP4, ready for publishing: {VIDEO_FILE.name}")

def record_history():
    stories = json.loads(OUTPUT_FILE.read_text(encoding="utf-8")).get("news", [])
    if len(stories) != 1:
        raise ValueError("Expected exactly one published story")
    history = load_history()
    if normalize_headline(stories[0]["headline"]) not in {normalize_headline(value) for value in history}:
        history.append(stories[0]["headline"])
    save_json_atomically(HISTORY_FILE, {"headlines": history[-MAX_HISTORY:]})
    print("Publication history updated after confirmed upload.")

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["stage","record-history"])
    args=p.parse_args()
    (stage if args.action == "stage" else record_history)()
