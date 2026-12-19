import collections
import csv
import statistics as st

d = collections.defaultdict(list)
for r in csv.DictReader(open("trials.csv")):
    d[r["sample"], r["method"], r["path"]].append(r)
assert len(d) == 180
groups = collections.defaultdict(list)
for (sample, m, p), v in d.items():
    assert (
        sorted(int(r["rep"]) for r in v) == [1, 2, 3, 4, 5]
        and len({r["bytes"] for r in v}) == 1
    )
    for g in ["All", sample.split("-")[-2].upper(), sample.rsplit("-", 1)[0]]:
        groups[g, m, p].append(
            [
                int(v[0]["raw"]),
                int(v[0]["bytes"]),
                *[st.median(int(r[k]) for r in v) for k in ("encode_ns", "decode_ns")],
            ]
        )
with open("summary.csv", "w") as out:
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        [
            "series",
            "method",
            "path",
            "seconds",
            "raw_bytes",
            "compressed_bytes",
            "ratio",
            "encode_MB_s",
            "decode_MB_s",
        ]
    )
    for (g, m, p), v in sorted(groups.items()):
        raw, size, te, td = map(sum, zip(*v))
        row = [
            g,
            m,
            p,
            len(v),
            raw,
            size,
            round(raw / size, 4),
            round(1000 * raw / te, 2),
            round(1000 * raw / td, 2),
        ]
        w.writerow(row)
        if g in ("All", "AP", "LF"):
            print(*row)
