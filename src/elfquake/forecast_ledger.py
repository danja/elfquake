"""Prove that live forecasts existed before their windows opened (docs/etas-live.md).

    python -m elfquake.forecast_ledger add       # list new forecast files, local only
    python -m elfquake.forecast_ledger stamp     # the same, then get one signed time from FreeTSA
    python -m elfquake.forecast_ledger verify    # check files, order and signed times
    python -m elfquake.forecast_ledger publish   # copy the list and signed times to forecast-ledger/ for the next push

The ledger has one line per forecast: SHA-256, path. Lines are only ever added. A stamp is an RFC 3161
token over all lines so far, so it dates every forecast in them, and no line can be changed, removed
or slipped in later without breaking it. Only the SHA-256 of the ledger is sent. It does not reveal
the forecasts, their names or the project.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

REPORTS = Path("data/derived/reports")
PUBLIC = Path("forecast-ledger")
SERIES = ("seismic_cycle", "etas_live/forecasts", "etas_live/small/forecasts", "etas_live/shaking/forecasts",
          "etas_after_shock/forecasts", "etas_shock_chance_live/forecasts", "etas_shock_chance_live/shaking/forecasts")
SERVICE = "https://freetsa.org/tsr"
ROOT_CERTIFICATE = Path(__file__).with_name("freetsa-root.pem")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def forecast_files(reports):
    """Paths relative to `reports`, without scores and other files."""
    out = []
    for series in SERIES:
        names = [p for p in (reports / series).glob("*.json")
                 if series != "seismic_cycle" or re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json", p.name)]
        out += [p.relative_to(reports).as_posix() for p in names]
    return out


def read(home):
    """Ledger lines as (sha256, path)."""
    path = home / "ledger.txt"
    return [tuple(line.split("  ", 1)) for line in path.read_text().splitlines()] if path.exists() else []


def add(reports, home):
    """Append forecasts that are not listed yet, oldest first. Returns how many."""
    known = {path for _, path in read(home)}
    new = sorted((p for p in forecast_files(reports) if p not in known), key=lambda p: ((reports / p).stat().st_mtime, p))
    home.mkdir(parents=True, exist_ok=True)
    with (home / "ledger.txt").open("a") as handle:
        for path in new:
            handle.write(f"{digest((reports / path).read_bytes())}  {path}\n")
    return len(new)


def openssl(*args):
    return subprocess.run(["openssl", "ts", *map(str, args)], capture_output=True, text=True)


def token_time(token, sha256, certificate):
    """The signed time of a token over this SHA-256, or None if it does not verify."""
    if openssl("-verify", "-digest", sha256, "-in", token, "-CAfile", certificate).returncode:
        return None
    text = re.search(r"Time stamp: (.*) GMT", openssl("-reply", "-in", token, "-text").stdout)[1]
    text = re.sub(r"\.\d+", "", text)
    return datetime.strptime(" ".join(text.split()), "%b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc)


def ask(query, reply, service):
    subprocess.run(["curl", "-fsS", "-m", "30", "--retry", "3", "--retry-delay", "5", "-A", "curl",
                    "-H", "Content-Type: application/timestamp-query", "--data-binary", f"@{query}", "-o", str(reply), service],
                   check=True)


def stamp(home, service=SERVICE, certificate=ROOT_CERTIFICATE, request=ask):
    """Get a token for the ledger as it is now, unless it has one. Returns its time or None."""
    data = (home / "ledger.txt").read_bytes()
    target = home / "stamps" / f"{data.count(b'\n'):06d}.tsr"
    if not data or target.exists():
        return None
    target.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        query, reply = Path(folder) / "q", Path(folder) / "r"
        made = openssl("-query", "-digest", digest(data), "-sha256", "-cert", "-out", query)
        if made.returncode:
            raise RuntimeError(made.stderr)
        request(query, reply, service)
        when = token_time(reply, digest(data), certificate)
        if when is None:
            raise RuntimeError("the time service sent a token that does not verify")
        partial = target.with_suffix(".part")
        partial.write_bytes(reply.read_bytes())
        partial.replace(target)
    return when


def verify(reports, home, certificate=ROOT_CERTIFICATE):
    """Check every stamp and forecast. A forecast is proven if a valid stamp is earlier than its window."""
    lines = (home / "ledger.txt").read_bytes().splitlines(keepends=True) if (home / "ledger.txt").exists() else []
    out = {"proven": [], "not_proven": [], "changed": [], "missing": [], "bad_stamps": []}
    stamps = []
    for token in sorted((home / "stamps").glob("*.tsr")):
        count = int(token.stem)
        when = token_time(token, digest(b"".join(lines[:count])), certificate) if count <= len(lines) else None
        if when is None:
            out["bad_stamps"].append(token.name)
        else:
            stamps.append((count, when))
    for number, (sha256, path) in enumerate(read(home), 1):
        file = reports / path
        if not file.exists():
            out["missing"].append(path)
        elif digest(file.read_bytes()) != sha256:
            out["changed"].append(path)
        else:
            start = datetime.fromisoformat(json.loads(file.read_text())["start_utc"].replace("Z", "+00:00"))
            first = min((when for count, when in stamps if count >= number), default=None)
            out["proven" if first and first < start else "not_proven"].append(path)
    listed = {path for _, path in read(home)}
    out["not_listed"] = [p for p in forecast_files(reports) if p not in listed]
    return out


def publish(home, public):
    """Copy the ledger and stamps, only ever adding to what is public. Returns the number of lines."""
    new, old = (home / "ledger.txt").read_bytes(), public / "ledger.txt"
    if old.exists() and not new.startswith(old.read_bytes()):
        raise RuntimeError("the public list is not the start of the local one")
    tokens = sorted((home / "stamps").glob("*.tsr"))
    (public / "stamps").mkdir(parents=True, exist_ok=True)
    for token in tokens:
        copy = public / "stamps" / token.name
        if copy.exists() and copy.read_bytes() != token.read_bytes():
            raise RuntimeError(f"the public stamp {token.name} differs from the local one")
        copy.write_bytes(token.read_bytes())
    old.write_bytes(new)
    return new.count(b"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=("add", "stamp", "verify", "publish"))
    parser.add_argument("--reports", type=Path, default=REPORTS)
    args = parser.parse_args()
    home = args.reports / "forecast_ledger"
    if args.step == "verify":
        found = verify(args.reports, home)
        print(json.dumps({k: len(v) if k == "proven" else v for k, v in found.items()}, indent=1))
        raise SystemExit(bool(found["changed"] or found["missing"] or found["bad_stamps"]))
    if args.step == "publish":
        found = verify(args.reports, home)
        if found["changed"] or found["missing"] or found["bad_stamps"]:
            raise SystemExit("run `verify` first: the local list has a problem")
        print("lines in the public list:", publish(home, PUBLIC))
        return
    print("new forecasts listed:", add(args.reports, home))
    if args.step == "stamp":
        when = stamp(home)
        print("stamped at", when.isoformat() if when else "an earlier run, nothing new")


if __name__ == "__main__":
    main()
