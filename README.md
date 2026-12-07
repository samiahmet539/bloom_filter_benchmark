# Bloom Filter Memory Allocation Benchmark

A small, reproducible Python project that compares false-positive behavior under the same memory budget:

- **V0:** one ordinary Bloom filter for the whole dataset.
- **V1:** one filter per partition; memory is fixed and distributed according to the number of stored keys.
- **V2:** one filter per partition; memory is periodically reallocated using observed request counts.

The main question is: **When does workload-aware memory allocation reduce false positives enough to justify rebuilding the filters?** This project is an empirical benchmark, not a claim that the allocation idea is new.

## Run

Requires Python 3.10 or later. The benchmark itself uses only the standard library.

Install the project in editable mode from its root:

```bash
python -m pip install -e .
```

```bash
python -m bloom_filter_benchmark --dataset-size 100000 --queries 500000 --partitions 16 --bits-per-key 10 --distribution zipf --zipf-alpha 1.2 --negative-ratio 0.9 --shift-type abrupt --shift-interval 100000 --adaptation-interval 10000 --seed 42 --output results/run.txt
```

From a source checkout, set the source directory on the module path first:

```bash
# macOS/Linux
PYTHONPATH=src python -m bloom_filter_benchmark --help

# PowerShell
$env:PYTHONPATH = "src"
python -m bloom_filter_benchmark --help
```

The command writes a readable report to `results/run.txt`. It also writes `results/run.csv` and `results/run_timeseries.csv` as data files for spreadsheet analysis and plotting. The time-series output contains false-positive rate per request window. To draw the included plots, install the optional dependency and run:

```bash
python -m pip install -e ".[plots]"
python scripts/plot_results.py results/run.csv --out results/plots
```

## Repository map

```text
src/bloom_filter_benchmark/
  benchmark.py       Bloom filter, memory allocators, workload generator, V0/V1/V2 runner, CLI
scripts/
  plot_results.py   Plots actual CSV results; does not create benchmark data
docs/
  WALKTHROUGH_TR.md Beginner-friendly Turkish explanation of the code and design choices
```

The earlier C++ draft and the first standalone V0 experiment are intentionally excluded from this repository. They are kept separately as local reference material; this GitHub project is the Python benchmark only.

## Important measurement notes

- A fixed random seed produces a repeatable query trace. V0, V1 and V2 receive the exact same trace in each run.
- The evaluator uses known labels only to count false positives and false negatives. V2 sees partition request counts, not query labels.
- V2 treats total request frequency as a proxy for negative-query frequency. This is reasonable for the synthetic generator because its positive/negative choice is independent of the selected partition, but the assumption must be revisited for real traces.
- The primary research metric is empirical false-positive rate among negative queries. Python query latency is secondary and describes this Python implementation, not C++ production performance.
- `filter_memory_bytes` measures packed filter bytes. It excludes Python object overhead, the original keys retained for rebuilding, the stored query trace, and peak memory while a rebuild constructs replacement filters.
- No benchmark results are included. Results must come from actually running the program.

See [the Turkish walkthrough](docs/WALKTHROUGH_TR.md) for the code flow, formulas, and implementation choices in beginner-friendly language.

Open [the interactive V2 walkthrough](docs/V2_INTERACTIVE_TR.html) in a browser to step through the source code and inspect an example memory reallocation.
