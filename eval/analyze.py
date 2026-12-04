#!/usr/bin/env python3
import json
import sys
import statistics
from collections import defaultdict, Counter


def load(path):
    events = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return events


def percentile(values, p):
    if not values:
        return None
    values = sorted(values)
    k = (len(values) - 1) * p / 100
    f, c = int(k), min(int(k) + 1, len(values) - 1)
    return values[f] + (values[c] - values[f]) * (k - f)


def analyze(path):
    ev = load(path)
    attempts = [e for e in ev if e.get("event") == "llm.attempt"]
    cache_hits = [e for e in ev if e.get("event") == "draft.cache_hit"]

    print("=" * 60)
    print(
        f"ВСЬОГО подій: {len(ev)}  |  llm.attempt: {len(attempts)}  "
        f"|  cache_hit: {len(cache_hits)}"
    )

    ok = [a for a in attempts if a.get("status") == "ok"]
    durs = [a["duration_ms"] for a in ok if a.get("duration_ms")]
    if durs:
        print("\n[ТРИВАЛІСТЬ, мс]")
        print(
            f"  n={len(durs)}  медіана={statistics.median(durs):.0f}  "
            f"p95={percentile(durs, 95):.0f}  max={max(durs):.0f}  min={min(durs):.0f}"
        )
        slow = sorted(ok, key=lambda a: a.get("duration_ms", 0), reverse=True)[:5]
        print("  ТОП-5 найповільніших:")
        for a in slow:
            print(
                f"    draft={a.get('draft_id')} model={a.get('model')} "
                f"dur={a.get('duration_ms')}ms first_token={a.get('first_token_ms')}ms"
            )
        ft = [a["first_token_ms"] for a in ok if a.get("first_token_ms")]
        if ft:
            print(f"  до першого фрагмента: медіана={statistics.median(ft):.0f}ms")
            gen = [
                a["duration_ms"] - a["first_token_ms"]
                for a in ok
                if a.get("first_token_ms")
            ]
            print(f"  генерація (dur - first): медіана={statistics.median(gen):.0f}ms")

    failed = [a for a in attempts if a.get("status") == "error"]
    print(f"\n[НЕВДАЛІ] {len(failed)} з {len(attempts)}")
    by_kind = Counter(a.get("kind") for a in failed)
    for k, v in by_kind.most_common():
        print(f"  kind={k}: {v}")
    by_draft = defaultdict(list)
    for a in attempts:
        by_draft[a.get("draft_id")].append(a)
    rescued = 0
    failed_drafts = 0
    for d, lst in by_draft.items():
        statuses = [x.get("status") for x in lst]
        if statuses and statuses[0] == "error":
            if "ok" in statuses:
                rescued += 1
            else:
                failed_drafts += 1
    print(f"  чернеток, врятованих повтором: {rescued}")
    print(f"  чернеток, що остаточно впали: {failed_drafts}")

    print("\n[ПОВТОРНІ]")
    draft_attempts = Counter(a.get("draft_id") for a in attempts)
    multi = {d: c for d, c in draft_attempts.items() if c > 1}
    print(f"  чернеток з >1 спробою: {len(multi)}")
    print(f"  влучань у кеш: {len(cache_hits)}")

    print("\n[ВИТРАТИ]")
    total = sum(a.get("cost", 0) for a in attempts)
    by_day = defaultdict(float)
    by_model = defaultdict(float)
    failed_cost = 0.0
    for a in attempts:
        ts = a.get("ts", "")[:10]
        by_day[ts] += a.get("cost", 0)
        by_model[a.get("model", "?")] += a.get("cost", 0)
        if a.get("status") == "error":
            failed_cost += a.get("cost", 0)
    print(f"  разом: ${total:.6f}")
    for d, c in sorted(by_day.items()):
        print(f"    {d}: ${c:.6f}")
    for m, c in by_model.items():
        print(f"    model={m}: ${c:.6f}")
    print(f"  вартість невдалих спроб: ${failed_cost:.6f}")

    print("\n[КЕШ]")
    total_reqs = len(attempts) + len(cache_hits)
    if total_reqs:
        print(
            f"  частка влучань: {len(cache_hits) / total_reqs * 100:.1f}% "
            f"({len(cache_hits)}/{total_reqs})"
        )


if __name__ == "__main__":
    analyze(sys.argv[1] if len(sys.argv) > 1 else "logs/app.jsonl")