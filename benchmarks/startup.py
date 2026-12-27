"""Time ``meteormind`` commands from process start to exit, without the network.

Every run is a fresh interpreter with its own empty data folder, so this
includes import time. Pass ``--src`` more than once to compare source trees
(for example a checkout of main and your branch); runs alternate between
them so that background noise affects both alike::

    python benchmarks/startup.py
    python benchmarks/startup.py --src ../main/src --src src --runs 15

Results are medians in milliseconds.
"""

from __future__ import annotations

import argparse
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

COMMANDS = {
    "python (empty)": ["-c", "pass"],
    "--version": ["-m", "meteormind", "--version"],
    "--demo current": ["-m", "meteormind", "--demo", "current", "London"],
    "favorites": ["-m", "meteormind", "favorites"],
    "config": ["-m", "meteormind", "config"],
    "report history": ["-m", "meteormind", "report", "history"],
}


def run_once(src: Path, args: list[str]) -> float:
    with tempfile.TemporaryDirectory() as home:
        env = {**os.environ, "PYTHONPATH": str(src), "METEORMIND_HOME": home}
        for name in ("OPENWEATHER_API_KEY", "WEATHER_API_KEY"):
            env.pop(name, None)
        start = time.perf_counter()
        subprocess.run(
            [sys.executable, *args], env=env, cwd=home, check=True, stdout=subprocess.DEVNULL
        )
        return (time.perf_counter() - start) * 1000


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    default_src = Path(__file__).resolve().parents[1] / "src"
    parser.add_argument("--src", type=Path, action="append", help="source tree (repeatable)")
    parser.add_argument("--runs", type=int, default=10, help="runs per command (default 10)")
    args = parser.parse_args(argv)
    sources: list[Path] = [s.resolve() for s in args.src or [default_src]]

    times: dict[tuple[str, Path], list[float]] = {}
    for n in range(args.runs):
        for name, command in COMMANDS.items():
            order = sources if n % 2 == 0 else sources[::-1]
            for src in order:
                times.setdefault((name, src), []).append(run_once(src, command))

    header = "".join(f"{f'[{i}]':>12}" for i in range(len(sources)))
    for i, src in enumerate(sources):
        print(f"[{i}] {src}")
    print(f"{'command':<18}{header}")
    for name in COMMANDS:
        medians = "".join(f"{statistics.median(times[name, src]):>12.1f}" for src in sources)
        print(f"{name:<18}{medians}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
