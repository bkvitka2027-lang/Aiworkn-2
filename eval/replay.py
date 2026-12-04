#!/usr/bin/env python3
import argparse
import json
import random
import statistics
import time
import httpx

BASE = "http://127.0.0.1:8000"

FACTS_POOL = [
    ["order 123", "paid", "shipped"],
    ["order 124", "refund requested"],
    ["order 125", "delivered"],
    ["order 126", "payment failed"],
]
QUERIES = [
    "Коли буде доставка?",
    "Де моє замовлення?",
    "Хочу повернути товар.",
    "Чому платіж не пройшов?",
]


def make_flow(seed: int, n: int):
    rnd = random.Random(seed)
    flow = []
    for i in range(n):
        flow.append({
            "client_id": f"c{rnd.randint(1, 3)}",
            "facts": rnd.choice(FACTS_POOL),
            "query": rnd.choice(QUERIES),
            "fresh": False,
        })
    for _ in range(max(1, n // 5)):
        flow.append(rnd.choice(flow).copy())
    return flow


def run(flow, fresh_all=False):
    results = []
    with httpx.Client(timeout=60) as client:
        for item in flow:
            body = dict(item)
            if fresh_all:
                body["fresh"] = True
            t0 = time.time()
            r = client.post(f"{BASE}/api/drafts", json=body)
            dt = (time.time() - t0) * 1000
            try:
                data = r.json()
            except Exception:
                data = {}
            results.append({
                "status": r.status_code,
                "cached": data.get("cached", False),
                "cost": data.get("cost", 0.0),
                "duration_ms": dt,
                "attempts": data.get("attempts", 1 if r.status_code == 200 else 0),
            })
    return results


def summarize(name, results):
    total = len(results)
    ok = [x for x in results if x["status"] == 200]
    cached = [x for x in ok if x["cached"]]
    durs = [x["duration_ms"] for x in ok]
    cost = sum(x["cost"] for x in ok)
    print(f"\n=== {name} ===")
    print(f"  запитів: {total}, успішних: {len(ok)}, з кешу: {len(cached)}")
    print(f"  частка влучань: {len(cached) / max(len(ok), 1) * 100:.1f}%")
    print(f"  вартість: ${cost:.6f}")
    if durs:
        print(f"  медіана: {statistics.median(durs):.0f}ms, max: {max(durs):.0f}ms")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--out", type=str, default="")
    args = ap.parse_args()

    flow = make_flow(args.seed, args.n)

    r_nocache = run(flow, fresh_all=True)
    r_cache = run(flow, fresh_all=False)

    summarize("БЕЗ кешу (fresh)", r_nocache)
    summarize("З кешем", r_cache)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"no_cache": r_nocache, "cache": r_cache}, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()