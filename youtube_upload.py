import argparse
import json
import re
from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

BASE_DIR = Path(__file__).resolve().parent
CLIENT_SECRET = BASE_DIR / "client_secret.json"
TOKEN_FILE = BASE_DIR / "token.json"
VIDEO_FILE = BASE_DIR / "output" / "daily_news_short.mp4"
METADATA_FILE = BASE_DIR / "data" / "youtube_metadata.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


from fetch_news import format_short_title

MAX_TITLE_CHARS = 100
MAX_DESCRIPTION_CHARS = 5000


def fit_youtube_title(raw_title, limit=MAX_TITLE_CHARS):
    """Trim a video title on a word boundary while keeping a trailing #Shorts tag intact."""
    text = " ".join(str(raw_title or "").split()).strip()
    if len(text) <= limit:
        return text
    has_shorts = text.casefold().endswith("#shorts")
    suffix = " #Shorts" if has_shorts else ""
    core = text[:-len("#shorts")].rstrip(" |-–—") if has_shorts else text
    return format_short_title(core, suffix=suffix, limit=limit)


def format_youtube_description(metadata, override=None, max_chars=MAX_DESCRIPTION_CHARS):
    """Return the YouTube description with hashtags appended within the API limit."""
    description = (override if override is not None else metadata["description"]).strip()
    if override is not None:
        return description[:max_chars]
    raw_tags = metadata.get("hashtags", [])
    if not isinstance(raw_tags, list):
        return description[:max_chars]
    # Keep #Shorts first so it is never dropped if description length approaches 5,000 chars.
    ordered = sorted(
        (str(tag).strip() for tag in raw_tags if str(tag).strip()),
        key=lambda tag: tag.casefold() != "#shorts",
    )
    pending = []
    seen = set()
    lower_desc = description.casefold()
    for tag in ordered:
        folded = tag.casefold()
        already_present = re.search(rf"(?<!\S){re.escape(folded)}(?!\S)", lower_desc) is not None
        if already_present or folded in seen:
            continue
        candidate_suffix = " ".join(pending + [tag])
        if len(description) + 2 + len(candidate_suffix) <= max_chars:
            pending.append(tag)
            seen.add(folded)
    if pending:
        return f"{description}\n\n{' '.join(pending)}"
    return description[:max_chars]


def load_metadata():
    if not METADATA_FILE.is_file():
        raise FileNotFoundError(
            f"Metadata not found: {METADATA_FILE}. Run fetch_news.py first."
        )
    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    for key in ("title", "description", "tags"):
        if not metadata.get(key):
            raise ValueError(f"Generated metadata is missing '{key}'.")
    if len(metadata["description"]) > MAX_DESCRIPTION_CHARS:
        raise ValueError("Generated description exceeds YouTube's 5,000-character limit; credits were not removed.")
    if not metadata.get("image_credits"):
        raise ValueError("Generated metadata contains no image credits; refusing publication.")
    return metadata


def get_credentials():
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        if not CLIENT_SECRET.exists():
            raise FileNotFoundError("Project folder mein client_secret.json file rakho.")
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
        creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return creds


def main():
    parser = argparse.ArgumentParser(description="Upload the generated news video.")
    parser.add_argument("--title")
    parser.add_argument("--description")
    parser.add_argument("--privacy", choices=["private", "unlisted", "public"],
                        default="private")
    args = parser.parse_args()
    metadata = load_metadata()

    if not VIDEO_FILE.exists():
        raise FileNotFoundError(f"Video not found: {VIDEO_FILE}. Run make_video.py first.")

    title = fit_youtube_title(args.title or metadata["title"])
    description = format_youtube_description(metadata, args.description)
    tags = metadata.get("tags", [])
    youtube = build("youtube", "v3", credentials=get_credentials())
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": "25",
            "defaultLanguage": "hi",
            "defaultAudioLanguage": "hi",
        },
        "status": {"privacyStatus": args.privacy, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(VIDEO_FILE), mimetype="video/mp4", resumable=True)
    result = youtube.videos().insert(part="snippet,status", body=body,
                                     media_body=media).execute()
    video_id = result.get("id")
    if not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise RuntimeError("YouTube upload returned no valid video ID; do not retry an uncertain upload automatically.")
    print("Upload completed successfully!")
    print("Video ID:", video_id)
    print("Video URL:", f"https://www.youtube.com/watch?v={video_id}")
    actual_privacy = result.get("status", {}).get("privacyStatus", "not returned")
    print("Requested privacy:", args.privacy)
    print("Actual privacy returned by YouTube:", actual_privacy)
    if actual_privacy != args.privacy:
        print("WARNING: Upload exists, but requested public visibility is not confirmed. Do not retry.")


if __name__ == "__main__":
    main()

