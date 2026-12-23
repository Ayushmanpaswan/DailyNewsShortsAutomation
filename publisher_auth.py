"""Non-publishing publisher authentication checks; never log raw OAuth responses."""
import argparse
import json
import os
from pathlib import Path

YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def check_youtube(token_json, save_path=None):
    from google.auth.exceptions import RefreshError, TransportError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    try:
        data = json.loads(token_json)
    except (TypeError, ValueError):
        raise RuntimeError("YOUTUBE_TOKEN_JSON is missing or malformed; replace it with fresh token.json.") from None
    if not isinstance(data, dict) or not all(data.get(key) for key in ("refresh_token", "client_id", "client_secret")):
        raise RuntimeError("YOUTUBE_TOKEN_JSON is incomplete; reauthorize and replace the secret.")
    try:
        creds = Credentials.from_authorized_user_info(data, [YOUTUBE_SCOPE])
        creds.refresh(Request())
    except RefreshError as exc:
        # Read only recognized error codes, never display provider response text.
        response = next((arg for arg in exc.args if isinstance(arg, dict)), {})
        code = response.get("error")
        if code == "invalid_grant":
            message = "YouTube OAuth invalid_grant: refresh token expired or revoked; reauthorize locally and replace YOUTUBE_TOKEN_JSON."
        elif code in ("invalid_client", "unauthorized_client"):
            message = "YouTube OAuth client authorization failed; verify the Desktop OAuth client and reauthorize."
        else:
            message = "YouTube OAuth RefreshError: reauthorize locally and replace YOUTUBE_TOKEN_JSON; check Google Auth Platform Audience status."
        raise RuntimeError(message) from None
    except TransportError:
        raise RuntimeError("YouTube OAuth transport failure; check connectivity and retry authentication only.") from None
    except (TypeError, ValueError):
        raise RuntimeError("YouTube OAuth credential format is invalid; regenerate token.json.") from None
    if not creds.valid:
        raise RuntimeError("YouTube refresh did not produce valid credentials.")
    if creds.granted_scopes is not None and YOUTUBE_SCOPE not in creds.granted_scopes:
        raise RuntimeError("YouTube OAuth upload scope missing; reauthorize with youtube.upload.")
    if save_path is not None:
        fd = os.open(save_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(creds.to_json())
    print("YouTube OAuth refresh passed; no video uploaded.")


def check_facebook():
    from facebook_upload import verify_page
    page_id = os.environ.get("FB_PAGE_ID", "").strip()
    token = os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip()
    if not page_id.isdigit() or not token:
        raise RuntimeError("Missing or invalid FB_PAGE_ID or FB_PAGE_ACCESS_TOKEN.")
    verify_page(page_id, token, os.environ.get("FB_EXPECTED_USERNAME", "").strip())
    print("Facebook Page identity check passed; publishing permissions and actual upload are not tested.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("youtube", "facebook"))
    parser.add_argument("--save-youtube-token", action="store_true")
    args = parser.parse_args()
    try:
        if args.platform == "youtube":
            check_youtube(os.environ.get("YOUTUBE_TOKEN_JSON", ""), Path("token.json") if args.save_youtube_token else None)
        elif args.save_youtube_token:
            parser.error("--save-youtube-token only applies to youtube")
        else:
            check_facebook()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
