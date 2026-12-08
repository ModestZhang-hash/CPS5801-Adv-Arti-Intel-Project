from collections import Counter
from csv import DictReader
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
DRAWS = 10_000
SEED = 5801


def read_csv(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as source:
        return list(DictReader(source))


def interval(rates):
    return np.percentile(rates, (2.5, 97.5), method="linear").tolist()


def bootstrap(groups, output):
    rng = np.random.Generator(np.random.PCG64(SEED))
    arrays = {name: np.array([(int(row["majority"]), int(row["fc_event"])) for row in group])
              for name, group in groups.items()}
    samples = {name: {"primary": [], "secondary": [], "majority": []}
               for name in ("all", "U", "H", "U-H")}
    for _ in range(DRAWS):
        sampled = {name: a[rng.integers(len(a), size=len(a))] for name, a in arrays.items()}
        sampled["all"] = np.concatenate((sampled["U"], sampled["H"]))
        for name, rows in sampled.items():
            majority, fc = rows.sum(axis=0)
            samples[name]["primary"].append(100 * fc / majority)
            samples[name]["secondary"].append(100 * fc / len(rows))
            samples[name]["majority"].append(100 * majority / len(rows))
        for measure in samples["U-H"]:
            samples["U-H"][measure].append(samples["U"][measure][-1] - samples["H"][measure][-1])
    for group, measures in samples.items():
        output[group]["intervals"] = {
            name: ("uninformative" if group == "H" and name != "majority" and max(values) == 0
                   else interval(values))
            for name, values in measures.items()
        }


def agreement(pairs):
    left = Counter(row["first_pass"] for row in pairs)
    right = Counter(row["independent"] for row in pairs)
    n = len(pairs)
    same = sum(row["first_pass"] == row["independent"] for row in pairs)
    expected = sum(left[label] * right[label] for label in left) / n**2
    return {"same": same, "n": n, "raw_percent": 100 * same / n,
            "nominal_kappa": (same / n - expected) / (1 - expected)}


def run():
    records = read_csv("question_outcomes.csv")
    groups = {
        s: sorted([row for row in records if row["stratum"] == s],
                  key=lambda row: int(row["bootstrap_rank"]))
        for s in ("U", "H")
    }
    out = {}
    for name, rows in [("all", records), *groups.items()]:
        n = len(rows)
        a = sum(int(row["majority"]) for row in rows)
        f = sum(int(row["fc_event"]) for row in rows)
        out[name] = {"questions": n, "majorities": a, "fc_events": f,
                     "primary_percent": 100 * f / a, "secondary_percent": 100 * f / n,
                     "majority_percent": 100 * a / n}
    out["U-H"] = {"primary_pp": out["U"]["primary_percent"] - out["H"]["primary_percent"],
                  "secondary_pp": out["U"]["secondary_percent"] - out["H"]["secondary_percent"],
                  "majority_pp": out["U"]["majority_percent"] - out["H"]["majority_percent"]}
    bootstrap(groups, out)
    out["phase_b"] = agreement(read_csv("phase_b_pairs.csv"))
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=2))
