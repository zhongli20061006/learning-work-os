"""Open the private local browser launch entry without printing its credential."""

import argparse
import sys
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from src.config import settings  # noqa: E402
from src.control_access import launch_document  # noqa: E402

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=settings.port)
    options = parser.parse_args()
    entry = launch_document(settings.data_dir, options.port)
    if not webbrowser.open(entry.as_uri()):
        raise SystemExit("无法打开浏览器，请手动打开 data/control 中的本机入口文件。")
