"""Print nearest-rank latency percentiles for successful requests by operation."""
import csv
import sys
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "results"
for file in sorted(folder.glob("*-*.csv")):
    with file.open(newline="") as data:
        rows = list(csv.DictReader(data))
    print(file.stem, len(rows), Counter(row["error"] for row in rows if row["error"]))
    for op, target in (("create", 1000), ("update", 500), ("dashboard", None), ("analytics", None)):
        group = [row for row in rows if row["op"] == op]
        times = sorted(float(row["ms"]) for row in group if row["ok"] == "1")
        pct = [round(times[ceil(len(times)*q)-1]) for q in (0.5, 0.95, 1)] if times else []
        hits = sum(t <= target for t in times) if target else "-"
        if op in ("create", "update") and "first_write_ms" in group[0]:
            ok = [row for row in group if row["ok"] == "1"]
            if ok:
                print("median first write ms", median(float(row["first_write_ms"]) for row in ok),
                      "median fraction", round(median(float(row["first_write_ms"]) / float(row["ms"]) for row in ok), 3))
        print(op, f"{len(times)}/{len(group)}", pct, "within target", hits)
