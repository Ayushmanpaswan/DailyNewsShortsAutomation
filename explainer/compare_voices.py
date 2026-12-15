"""Try one additional Edge-listed native male Hindi voice in the preview only."""
import asyncio

import edge_tts

from explainer.phase1 import DEFAULT_OUTPUT, VOICE, natural_demo, render_voiceover


async def main():
    voices = await edge_tts.list_voices()
    options = [
        voice["ShortName"] for voice in voices
        if voice.get("Locale") == "hi-IN" and voice.get("Gender") == "Male"
        and voice.get("ShortName") and voice["ShortName"] != VOICE
    ]
    print("Additional native Hindi male voices:", options)
    if not options:
        print("Only the primary male voice is available; no alternate generated.")
        return
    preferred = next((name for name in ("hi-IN-ArjunNeural", "hi-IN-RehaanNeural", "hi-IN-KunalNeural") if name in options), options[0])
    out = DEFAULT_OUTPUT / "alternate"
    out.mkdir(parents=True, exist_ok=True)
    result = await render_voiceover(natural_demo(), out, preferred)
    print("Alternate voice:", preferred, "duration:", result["duration_seconds"])


if __name__ == "__main__":
    asyncio.run(main())
