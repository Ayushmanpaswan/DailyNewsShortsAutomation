# Daily News Shorts Automation

**Active production format:** one fresh Hindi news explainer, exactly 20 seconds,
1080×1920 at 30 FPS with male narration, synchronized captions, and original
background audio. A context-matched licensed image is attempted first; if none
passes the checks, a clearly labeled source-derived infographic is used instead.
No unrelated or simulated news photograph is used. Articles are attributed to
the source; the system skips insufficient or sensitive material rather than
inventing explanations.

## Local generation (no upload)
Install FFmpeg, Noto Hindi fonts and dependencies:
```sh
python -m pip install -r requirements.txt
python main.py
```
The video, captions, narration, credits and metadata are in
`output/explainer_live_preview/`.

## Publishing
The existing GitHub Actions schedule is retained. Manual workflow dispatch defaults to authentication-only (no publishing). Only explicitly turning off auth_only or changing the main-branch publish request file requests publication. Ordinary pushes do not publish. The workflow fetches one
fresh eligible story, validates source and 20-second media, and attempts YouTube
and Facebook independently with existing secrets. Facebook also verifies that
the Page token belongs to the configured requested Page. If neither upload is
confirmed the story is not added to publication history.

Secrets required: `YOUTUBE_TOKEN_JSON`, `FB_PAGE_ID`, and
`FB_PAGE_ACCESS_TOKEN`. Never include token files in commits or artifacts.

The original 12-second two-poster code remains in the repository for
compatibility, but is not used by the active default or publishing workflow.

```sh
python -m unittest discover -s tests -v
```

See [explainer/README.md](explainer/README.md) for historical development notes.

## Recover expired credentials without uploading

1. In Google Auth Platform → Audience, verify whether the external OAuth app is in Testing. Testing authorizations can expire after seven days. If appropriate for your app, use In production and complete any required consent/verification before obtaining a fresh token.
2. Locally, run `python reauthorize_youtube.py`, select the intended YouTube channel, and grant offline access. Replace the repository Actions secret `YOUTUBE_TOKEN_JSON` with the full new token.json directly in GitHub Settings. Never paste it into chat or commit it.
3. In Meta Graph API Explorer, select the correct app and authorized Page, obtain a valid Page access token with the required Page permissions (including pages_manage_posts and pages_read_engagement), and verify it belongs to newsandawarenesstez. Replace FB_PAGE_ACCESS_TOKEN and verify the numeric FB_PAGE_ID in GitHub Actions secrets. A code 190 means the current OAuth token is invalid.
4. In Actions → Build and publish Daily News Shorts → Run workflow, keep auth_only checked. The independent checks refresh YouTube OAuth and verify Facebook Page identity, without media generation or posting. This does not prove upload permissions or publication success.
5. Only explicitly disable auth_only for a manual public upload after reviewing and approving publication. Existing scheduled jobs continue on their normal schedule.
