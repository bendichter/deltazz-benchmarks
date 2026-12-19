import collections
import csv
import glob
import json
import statistics as st
from pathlib import Path

samples = collections.defaultdict(list)
for r in csv.DictReader(open("trials.csv")):
    samples[r["sample"], r["codec"]].append(r)
assert len(samples) == 210
groups = collections.defaultdict(list)
for (s, c), rows in samples.items():
    assert sorted(int(r["rep"]) for r in rows) == [1, 2, 3, 4, 5]
    assert len({r["compressed"] for r in rows}) == 1
    group = s.rsplit("-", 1)[0]
    for g in [group, "All", "AP" if group.endswith("ap") else "LF"]:
        groups[g, c].append(
            [
                int(rows[0]["raw"]),
                int(rows[0]["compressed"]),
                *(
                    st.median(float(r[k]) for r in rows)
                    for k in ["encode_s", "decode_s"]
                ),
            ]
        )
with open("summary.csv", "w") as f:
    w = csv.writer(f)
    w.writerow(
        [
            "series",
            "codec",
            "chunks",
            "raw_bytes",
            "compressed_bytes",
            "ratio",
            "encode_MB_s",
            "decode_MB_s",
            "execution",
        ]
    )
    for (g, c), vals in sorted(groups.items()):
        a, b, t, u = map(sum, zip(*vals))
        w.writerow(
            [
                g,
                c,
                len(vals),
                a,
                b,
                round(a / b, 5),
                round(a / 1e6 / t, 2),
                round(a / 1e6 / u, 2),
                "Rosetta x86_64" if c.startswith("Sprintz") else "arm64",
            ]
        )
manifest = {s: json.loads(Path(s + ".json").read_text()) for s, c in samples}
Path("inputs.json").write_text(json.dumps(manifest, indent=2, sort_keys=True))
