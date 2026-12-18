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
The existing GitHub Actions schedule is retained. Workflow dispatch or an
explicit main-branch change to `data/publish_request.txt` also initiates a
single publish run. Ordinary pushes do not publish. The workflow fetches one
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
