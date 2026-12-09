"""Start the local demo app on 127.0.0.1:18018 (S18_PORT).

    python scripts/serve.py                  # scripted stand-in, $0, ignores .env
    python scripts/serve.py --mode live      # Claude Haiku 5.5 through the gateway copy: needs .env with a
                                             # stage-only key and S18_SPEND_CAP_USD (owner's approval first)

Only `--mode live` reads .env, so a key in .env is never used by accident.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=["scripted", "adversarial", "live"], default="scripted")
    args = parser.parse_args(argv)
    if args.mode != "live":
        os.environ["S18_NO_DOTENV"] = "1"
    os.environ["S18_PROVIDER_MODE"] = args.mode
    # The synthetic stays are fixed around this simulated date (docs/PLAN.md); on the real date they have all ended.
    os.environ.setdefault("S18_TODAY", "2026-11-02")
    os.environ.setdefault("S18_NOW", "2026-11-02T10:00:00")
    sys.path.insert(0, str(ROOT / "src"))
    from guestmem import web  # imported after the environment is set

    web.main()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
