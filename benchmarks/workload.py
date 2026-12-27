"""Time the in-process work behind common commands, without the network.

Each scenario runs against a fresh data folder populated with favorites and
a full query history, using the demo provider or the real client answered
from the recorded responses in ``tests/fixtures``::

    python benchmarks/workload.py                 # every scenario
    python benchmarks/workload.py compare history # some of them
    python benchmarks/workload.py --history 1000  # a larger history

Results are the median of several runs, in milliseconds.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import statistics
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

try:
    import meteormind  # noqa: F401
except ImportError:  # running from a checkout without installing
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import requests
from requests.adapters import BaseAdapter

from meteormind.api import WeatherAPIHandler
from meteormind.cache import ResponseCache
from meteormind.cli import main
from meteormind.demo import DemoWeatherClient
from meteormind.models import WeatherQuery
from meteormind.preferences import Preferences
from meteormind.service import WeatherService
from meteormind.storage import DataStore

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
PLACES = ["London", "Paris", "Tokyo", "New York", "Sydney"]
PLACES += ["Cairo", "Reykjavik", "Singapore", "Cape Town", "Toronto"]
API_KEY = "0123456789abcdef0123456789abcdef"


class RecordedResponses(BaseAdapter):
    """A transport that answers every request from the recorded fixtures."""

    ROUTES: ClassVar[dict[str, str]] = {
        "/geo/1.0/direct": "geocode_london.json",
        "/data/2.5/weather": "weather_london.json",
        "/data/2.5/forecast": "forecast_london.json",
    }

    def __init__(self) -> None:
        super().__init__()
        self.bodies = {path: (FIXTURES / name).read_bytes() for path, name in self.ROUTES.items()}
        self.count = 0

    def send(
        self,
        request: requests.PreparedRequest,
        stream: bool = False,
        timeout: float | tuple[float, float] | tuple[float, None] | None = None,
        verify: bool | str = True,
        cert: bytes | str | tuple[bytes | str, bytes | str] | None = None,
        proxies: Mapping[str, str] | None = None,
    ) -> requests.Response:
        self.count += 1
        response = requests.Response()
        response.status_code = 200
        response.request = request
        response._content = self.bodies[request.path_url.split("?")[0]]
        return response

    def close(self) -> None:
        pass


def populate(directory: Path, history: int) -> None:
    """Ten favorites and ``history`` recent current-weather lookups."""
    demo = DemoWeatherClient()
    store = DataStore(directory)
    locations = [demo.get_location_by_name(name) for name in PLACES]
    store.save_favorite_locations(locations)
    start = datetime.now() - timedelta(minutes=history)
    store.save_history(
        WeatherQuery(loc, start + timedelta(minutes=n), demo.get_current_weather(loc))
        for n, loc in ((n, locations[n % len(locations)]) for n in range(history))
    )
    store.save_preferences(Preferences(history_limit=max(history, 10)))


def cli(*argv: str) -> Callable[[Path], object]:
    def run(_home: Path) -> object:
        with contextlib.redirect_stdout(io.StringIO()):
            return main(list(argv))

    return run


def client_lookups(home: Path) -> object:
    """Current weather and forecasts for every favorite through the real client."""
    transport = RecordedResponses()
    session = requests.Session()
    session.mount("https://", transport)
    store = DataStore(home)
    cache = ResponseCache(store.cache_file)
    client = WeatherAPIHandler(API_KEY, session=session, cache=cache)
    service = WeatherService(store, client, cache=cache)  # wired like WeatherService.create
    service.current_weather_for_many(service.favorites)
    service.forecast_for_many(service.favorites)
    return transport.count


def load_history(home: Path) -> object:
    return len(DataStore(home).load_history())


def save_history(home: Path) -> object:
    store = DataStore(home)
    store.save_history(store.load_history())
    return None


SCENARIOS: dict[str, Callable[[Path], object]] = {
    "current": cli("--demo", "current", "London"),
    "compare": cli("--demo", "report", "compare"),
    "forecast-compare": cli("--demo", "report", "forecast-compare"),
    "history": cli("--demo", "report", "history"),
    "client": client_lookups,
    "load-history": load_history,
    "save-history": save_history,
}


def measure(scenario: Callable[[Path], object], history: int, runs: int) -> float:
    times = []
    for _ in range(runs):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            populate(home, history)
            os.environ["METEORMIND_HOME"] = str(home)
            start = time.perf_counter()
            scenario(home)
            times.append(time.perf_counter() - start)
    return statistics.median(times) * 1000


def main_(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("scenarios", nargs="*", metavar="SCENARIO", help=", ".join(SCENARIOS))
    parser.add_argument("--history", type=int, default=100, help="history entries (default 100)")
    parser.add_argument("--runs", type=int, default=7, help="runs per scenario (default 7)")
    parser.add_argument("--json", action="store_true", help="print the results as JSON")
    args = parser.parse_args(argv)
    unknown = set(args.scenarios) - set(SCENARIOS)
    if unknown:
        parser.error(f"unknown scenario: {', '.join(sorted(unknown))}")
    for name in ("OPENWEATHER_API_KEY", "WEATHER_API_KEY"):
        os.environ.pop(name, None)
    results: dict[str, Any] = {}
    for name in args.scenarios or SCENARIOS:
        results[name] = round(measure(SCENARIOS[name], args.history, args.runs), 2)
        if not args.json:
            print(f"{name:<18} {results[name]:>9.2f} ms")
    if args.json:
        print(json.dumps(results))
    return 0


if __name__ == "__main__":
    sys.exit(main_())
