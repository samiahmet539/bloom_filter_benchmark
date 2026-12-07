#!/usr/bin/env python3
"""Reproducible Bloom filter allocation benchmark (Python 3 standard library)."""
from __future__ import annotations
import argparse, hashlib, math, random, time
from dataclasses import dataclass
from pathlib import Path


class BloomFilter:
    def __init__(self, bit_count: int, hash_count: int):
        if bit_count <= 0 or hash_count <= 0:
            raise ValueError("bit_count and hash_count must be positive")
        self.m, self.k = bit_count, hash_count
        self.bits = bytearray((bit_count + 7) // 8)

    @staticmethod
    def optimal_k(m: int, n: int) -> int:
        if m <= 0 or n <= 0:
            raise ValueError("m and n must be positive")
        return max(1, round((m / n) * math.log(2)))

    @staticmethod
    def sized_for(n: int, p: float) -> "BloomFilter":
        if n <= 0 or not 0 < p < 1:
            raise ValueError("n must be positive and p must be in (0,1)")
        m = math.ceil(-n * math.log(p) / math.log(2) ** 2)
        return BloomFilter(m, BloomFilter.optimal_k(m, n))

    @staticmethod
    def _hashes(key: str) -> tuple[int, int]:
        raw = hashlib.blake2b(key.encode("utf-8"), digest_size=16).digest()
        a = int.from_bytes(raw[:8], "little")
        b = int.from_bytes(raw[8:], "little") | 1
        return a, b

    def _positions(self, key: str):
        a, b = self._hashes(key)
        for i in range(self.k):
            yield (a + i * b) % self.m

    def add(self, key: str) -> None:
        for bit in self._positions(key):
            self.bits[bit >> 3] |= 1 << (bit & 7)

    def possibly_contains(self, key: str) -> bool:
        return all(self.bits[bit >> 3] & (1 << (bit & 7)) for bit in self._positions(key))

    @property
    def memory_bytes(self) -> int:
        return len(self.bits)


def allocate_bits(counts: list[int], weights: list[float], budget_bits: int) -> list[int]:
    """Minimize sum(w_i exp(-c*m_i/n_i)); allocate whole bytes, minimum 8 bits/filter."""
    unit, floor_bits = 8, 8
    budget_bits = budget_bits // unit * unit
    p = len(counts)
    if budget_bits < p * floor_bits:
        raise ValueError("budget must provide at least 8 bits per partition")
    c = math.log(2) ** 2
    extra = budget_bits - p * floor_bits

    def required(lam: float) -> float:
        total = 0.0
        for n, w in zip(counts, weights):
            if n:
                raw = n / c * math.log(max(w, 1e-300) * c / (lam * n))
                total += max(0.0, raw - floor_bits)
        return total

    lo, hi = 1e-300, 1.0
    while required(hi) > extra:
        hi *= 2
    for _ in range(120):
        mid = (lo + hi) / 2
        if required(mid) > extra:
            lo = mid
        else:
            hi = mid
    result = [floor_bits] * p
    for i, (n, w) in enumerate(zip(counts, weights)):
        if n:
            raw = n / c * math.log(max(w, 1e-300) * c / (hi * n))
            result[i] = max(floor_bits, int(raw) // unit * unit)
    used = sum(result)
    while used > budget_bits:
        i = max(range(p), key=result.__getitem__)
        if result[i] <= floor_bits:
            raise RuntimeError("could not satisfy memory budget")
        result[i] -= unit
        used -= unit
    i = 0
    while used < budget_bits:
        result[i % p] += unit
        used += unit
        i += 1
    return result


def proportional_bits(counts: list[int], budget_bits: int) -> list[int]:
    p, unit = len(counts), 8
    budget_bits = budget_bits // unit * unit
    floor = [unit] * p
    remaining = budget_bits - p * unit
    total = sum(counts)
    if remaining < 0:
        raise ValueError("budget too small")
    for i, n in enumerate(counts):
        floor[i] += (remaining * n // total // unit) * unit if total else 0
    used, i = sum(floor), 0
    while used < budget_bits:
        floor[i % p] += unit
        used += unit
        i += 1
    return floor


def distribution_weights(c, request_index: int) -> list[float]:
    p = c.partitions
    if c.distribution == "uniform":
        w = [1.0] * p
    elif c.distribution == "zipf":
        w = [1 / ((i + 1) ** c.zipf_alpha) for i in range(p)]
    else:
        w = [0.01] * p
        h = max(1, round(p * c.hotspot_fraction))
        for i in range(h):
            w[i] = 1.0
    phase = request_index // c.shift_interval if c.shift != "none" else 0
    if phase:
        rotated = [0.0] * p
        for i, x in enumerate(w):
            rotated[(i + phase) % p] = x
        if c.shift == "gradual":
            t = (request_index % c.shift_interval) / c.shift_interval
            w = [(1-t)*x + t*y for x, y in zip(w, rotated)]
        else:
            w = rotated
    s = sum(w)
    return [x/s for x in w]


@dataclass
class Config:
    n: int; queries: int; partitions: int; bits_per_key: int
    distribution: str; zipf_alpha: float; hotspot_fraction: float
    negative_ratio: float; shift: str; shift_interval: int
    adaptation_interval: int; window: int; seed: int; output: Path


def run(c: Config):
    rng = random.Random(c.seed)
    keys = [[f"p{p}:key:{i}" for i in range(p, c.n, c.partitions)] for p in range(c.partitions)]
    counts = [len(x) for x in keys]
    trace = []
    for q in range(c.queries):
        p = rng.choices(range(c.partitions), weights=distribution_weights(c, q), k=1)[0]
        member = rng.random() >= c.negative_ratio and bool(keys[p])
        key = rng.choice(keys[p]) if member else f"p{p}:absent:{q}"
        trace.append((p, key, member))
    budget = (c.n * c.bits_per_key) // 8 * 8
    results, series = [], []
    for version in ("V0", "V1", "V2"):
        if version == "V0":
            one = BloomFilter(budget, BloomFilter.optimal_k(budget, c.n))
            for group in keys:
                for key in group: one.add(key)
            filters = None
        else:
            alloc = proportional_bits(counts, budget)
            filters = []
            for p in range(c.partitions):
                bf = BloomFilter(alloc[p], BloomFilter.optimal_k(alloc[p], max(1, counts[p])))
                for key in keys[p]: bf.add(key)
                filters.append(bf)
            one = None
        fp = fn = negatives = rebuilds = 0
        rebuild_seconds = 0.0
        observed = [0] * c.partitions
        latencies, wfp, wneg = [], 0, 0
        for index, (p, key, member) in enumerate(trace, 1):
            start = time.perf_counter_ns()
            answer = one.possibly_contains(key) if version == "V0" else filters[p].possibly_contains(key)
            latencies.append((time.perf_counter_ns()-start)/1000)
            if member and not answer: fn += 1
            if not member:
                negatives += 1
                if answer: fp += 1; wfp += 1
                wneg += 1
            observed[p] += 1
            if index % c.window == 0 or index == len(trace):
                series.append(dict(version=version, request_index=index, window_fpr=wfp/wneg if wneg else 0, false_positives=wfp, negative_queries=wneg))
                wfp = wneg = 0
            if version == "V2" and index % c.adaptation_interval == 0 and index < len(trace):
                start = time.perf_counter()
                total = sum(observed)
                weights = [x/total for x in observed] if total else [1/c.partitions]*c.partitions
                alloc = allocate_bits(counts, weights, budget)
                filters = []
                for part in range(c.partitions):
                    bf = BloomFilter(alloc[part], BloomFilter.optimal_k(alloc[part], max(1, counts[part])))
                    for stored in keys[part]: bf.add(stored)
                    filters.append(bf)
                rebuild_seconds += time.perf_counter()-start
                rebuilds += 1
                observed = [0] * c.partitions
        latencies.sort()
        query_total_us = math.fsum(latencies)
        total_us = query_total_us + rebuild_seconds * 1_000_000
        filt_bytes = one.memory_bytes if one else sum(x.memory_bytes for x in filters)
        results.append(dict(version=version, dataset_size=c.n, queries=c.queries, partitions=c.partitions,
            bits_per_key=c.bits_per_key, distribution=c.distribution, zipf_alpha=c.zipf_alpha,
            hotspot_fraction=c.hotspot_fraction, negative_ratio=c.negative_ratio, shift=c.shift,
            shift_interval=c.shift_interval, adaptation_interval=c.adaptation_interval, window=c.window,
            fpr=fp/negatives if negatives else 0, false_positives=fp, false_negatives=fn,
            filter_memory_bytes=filt_bytes, avg_query_us=query_total_us / len(latencies),
            total_ms=total_us / 1000, avg_total_us=total_us / len(latencies),
            p95_query_us=latencies[int(.95*(len(latencies)-1))], p99_query_us=latencies[int(.99*(len(latencies)-1))],
            rebuilds=rebuilds, rebuild_ms=rebuild_seconds*1000, seed=c.seed))
    return results, series


def write_text_report(path: Path, results: list[dict], series: list[dict]) -> None:
    """Write the benchmark summary and per-window results as a readable text report."""
    lines = [
        "BLOOM FILTER BENCHMARK RESULTS",
        "=" * 32,
    ]
    if results:
        settings = results[0]
        lines.extend([
            "",
            "COMMON SETTINGS",
            "---------------",
            f"Dataset size:          {settings['dataset_size']}",
            f"Queries:               {settings['queries']}",
            f"Partitions:            {settings['partitions']}",
            f"Bits per key:          {settings['bits_per_key']}",
            f"Distribution:          {settings['distribution']}",
            f"Zipf alpha:            {settings['zipf_alpha']}",
            f"Hotspot fraction:      {settings['hotspot_fraction']}",
            f"Negative query ratio:  {settings['negative_ratio']}",
            f"Shift:                 {settings['shift']}",
            f"Shift interval:        {settings['shift_interval']} queries",
            f"Adaptation interval:   {settings['adaptation_interval']} queries",
            f"Window:                {settings['window']} queries",
            f"Random seed:           {settings['seed']}",
            f"Output:                {path}",
            f"Filter memory:         {settings['filter_memory_bytes']} bytes",
        ])

    lines.extend(["", "SUMMARY", "-------"])
    for row in results:
        lines.extend([
            "",
            f"[{row['version']}]",
            f"False positive rate:   {row['fpr']:.8f}",
            f"False positives:       {row['false_positives']}",
            f"False negatives:       {row['false_negatives']}",
            f"Average query time:    {row['avg_query_us']:.4f} us",
            f"P95 query time:        {row['p95_query_us']:.4f} us",
            f"P99 query time:        {row['p99_query_us']:.4f} us",
            f"Rebuilds:              {row['rebuilds']}",
            f"Total rebuild time:    {row['rebuild_ms']:.4f} ms",
            f"Total time incl. rebuilds: {row['total_ms']:.4f} ms",
            f"Avg/query incl. rebuilds:  {row['avg_total_us']:.4f} us",
        ])

    lines.extend(["", "TIME SERIES", "-----------"])
    versions = list(dict.fromkeys(row["version"] for row in series))
    for version in versions:
        lines.extend([
            "",
            f"[{version}]",
            "Request index | False positive rate | False positives | Negative queries",
            "--------------|---------------------|-----------------|-----------------",
        ])
        for row in series:
            if row["version"] == version:
                lines.append(
                    f"{row['request_index']:13} | {row['window_fpr']:19.8f} | "
                    f"{row['false_positives']:15} | {row['negative_queries']:16}"
                )

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset-size',type=int,default=100000);p.add_argument('--queries',type=int,default=500000)
    p.add_argument('--partitions',type=int,default=16);p.add_argument('--bits-per-key',type=int,default=10)
    p.add_argument('--distribution',choices=['uniform','zipf','hotspot'],default='zipf');p.add_argument('--zipf-alpha',type=float,default=1.0)
    p.add_argument('--hotspot-fraction',type=float,default=.125);p.add_argument('--negative-ratio',type=float,default=.9)
    p.add_argument('--shift-type',choices=['none','abrupt','gradual'],default='abrupt')
    p.add_argument('--shift-interval',type=int,default=100000);p.add_argument('--adaptation-interval',type=int,default=10000)
    p.add_argument('--window',type=int,default=10000);p.add_argument('--seed',type=int,default=42);p.add_argument('--output',type=Path,default=Path('results/run.txt'))
    a=p.parse_args()
    if min(a.dataset_size,a.queries,a.partitions,a.bits_per_key,a.window,a.shift_interval,a.adaptation_interval)<=0: p.error('sizes and intervals must be positive')
    if not 0<=a.negative_ratio<=1:p.error('negative ratio must be in [0,1]')
    c=Config(a.dataset_size,a.queries,a.partitions,a.bits_per_key,a.distribution,a.zipf_alpha,a.hotspot_fraction,a.negative_ratio,a.shift_type,a.shift_interval,a.adaptation_interval,a.window,a.seed,a.output)
    results, series = run(c)
    write_text_report(a.output, results, series)
    print(f"Wrote report {a.output}; false negatives: {[r['false_negatives'] for r in results]}")
if __name__=='__main__': main()
