"""Local Daily News Shorts Automation entrypoint."""
import argparse
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PYTHON = sys.executable


def run_step(description, *args):
    print(f"\n{'=' * 45}\n{description}\n{'=' * 45}", flush=True)
    subprocess.run([PYTHON, *args], cwd=BASE_DIR, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--explainer", action="store_true",
                        help="Generate a non-publishing single-news cinematic preview.")
    args = parser.parse_args()
    try:
        run_step("Step 1: Select one fresh source story with licensed photo or original graphic", "fetch_news.py", "--explainer")
        run_step("Step 2: Generate 20-second Hindi cinematic news preview", "-m", "explainer.integrated")
        result = BASE_DIR / "output" / "explainer_live_preview" / "explainer_preview.mp4"
        print("\nSUCCESS! Video creation completed.")
        print(result)
    except Exception as error:
        print(f"\nERROR: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()

