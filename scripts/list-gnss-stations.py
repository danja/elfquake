#!/usr/bin/env python3
"""List GNSS stations with enough data in the 231 scored cells, longest record first.

Stations are chosen by place and record length only, never by where earthquakes happened.
"""
import argparse
import json
import math
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--holdings", type=Path, default=Path("data/raw/gnss/ngl/DataHoldings.txt"))
parser.add_argument("--cells", type=Path, required=True, help="any forecast file of the national live series")
parser.add_argument("--days", type=int, default=730, help="fewest daily positions")
options = parser.parse_args()

cells = set(json.loads(options.cells.read_text())["cells"])      # row * 26 + column, from 35 N, 6 E
chosen = []
for line in options.holdings.read_text().splitlines()[1:]:
    fields = line.split()
    if len(fields) < 11:
        continue
    latitude, longitude = float(fields[1]), (float(fields[2]) + 180) % 360 - 180
    row, column = math.floor((latitude - 35) / 0.5), math.floor((longitude - 6) / 0.5)
    if 0 <= row < 26 and 0 <= column < 26 and row * 26 + column in cells and int(fields[10]) >= options.days:
        chosen.append((-int(fields[10]), fields[0]))
print("\n".join(station for _, station in sorted(chosen)))
