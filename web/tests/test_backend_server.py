import argparse
import os
import sys
from secrets import compare_digest
from pathlib import Path

repo_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(repo_root / "backend"))

import uvicorn

from src.config import Settings
from src.control_access import control_capability
from src.main import create_app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    data_dir = Path(os.environ["PLAYWRIGHT_TEST_DATA_DIR"]).resolve()
    prepared_capability = control_capability(data_dir)
    expected_capability = os.environ["PLAYWRIGHT_CONTROL_CAPABILITY"]
    if not compare_digest(prepared_capability, expected_capability):
        raise RuntimeError("Playwright API and browser capabilities do not match.")
    (data_dir / "control" / "backend.pid").write_text(str(os.getpid()), encoding="ascii")
    configuration = Settings(data_dir=data_dir, deepseek_api_key="")
    application = create_app(configuration)
    uvicorn.run(
        application,
        host="127.0.0.1",
        port=args.port,
        log_level="warning",
    )


if __name__ == "__main__":
    main()
