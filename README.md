# Bloom Filter Memory Allocation Benchmark

A small, reproducible Python project that compares false-positive behavior under the same memory budget:

- **V0:** one ordinary Bloom filter for the whole dataset.
- **V1:** one filter per partition; memory is fixed and distributed according to the number of stored keys.
- **V2:** one filter per partition; memory is periodically reallocated using observed request counts.

## Run

Requires Python 3.10 or later. The benchmark itself uses only the standard library.

Install the project in editable mode from its root:

```bash
python -m pip install -e .
```

```bash
python -m bloom_filter_benchmark --dataset-size 100000 --queries 500000 --partitions 16 --bits-per-key 10 --distribution zipf --zipf-alpha 1.2 --negative-ratio 0.9 --shift-type abrupt --shift-interval 100000 --adaptation-interval 10000 --seed 42 --output results/run.txt
```

The command writes a single text report to `results/run.txt`. It includes a summary for each version and the false-positive rate per request window.

### Command-line options

The table shows the defaults used when you omit an option. The example above sets `--zipf-alpha 1.2` explicitly.

| Option | Default | What it controls |
| --- | --- | --- |
| `--dataset-size` | `100000` | Number of keys inserted before the benchmark starts. |
| `--queries` | `500000` | Number of queries each version processes. |
| `--partitions` | `16` | Number of partitions. V1 and V2 use one filter per partition. |
| `--bits-per-key` | `10` | Shared memory budget per stored key, in bits. Each partition filter needs at least one byte, so `dataset-size × bits-per-key` must be at least `8 × partitions`. |
| `--distribution` | `zipf` | How queries choose a partition. `uniform` gives all partitions equal probability, `zipf` uses symmetric weights around the busiest partition, and `hotspot` concentrates traffic in a small group of partitions. |
| `--zipf-alpha` | `1.0` | Controls the concentration of `zipf` traffic. At circular distance `d` from the center, the weight is `1 / (1 + d)^alpha` before normalization. Larger positive values concentrate more traffic near the center. |
| `--hotspot-fraction` | `0.125` | Fraction of partitions given higher query probability with `hotspot`. Use a value from `0` to `1`. The benchmark selects at least one hotspot partition. |
| `--negative-ratio` | `0.9` | Target fraction of queries for keys absent from the dataset. Choose a value from `0` (all queries for present keys when every partition has keys) to `1` (all queries for absent keys). |
| `--shift-type` | `abrupt` | How traffic moves between partitions. `none` keeps the starting distribution. `abrupt` rotates the distribution by one partition at the start of each new shift interval. |
| `--shift-interval` | `100000` | Number of queries per traffic shift interval. With `uniform`, rotating the distribution leaves all partition probabilities equal. |
| `--adaptation-interval` | `10000` | Number of queries between V2 memory reallocations and filter rebuilds. |
| `--window` | `10000` | Number of queries per reporting window for the false-positive rate. The report also includes the last window if it is shorter. |
| `--seed` | `42` | Random seed for generating the query sequence. Reuse it with the same settings to repeat that sequence. |
| `--output` | `results/run.txt` | Path to the text report. |

## Reading the report

V0, V1, and V2 receive the same query sequence. The false-positive rate is the fraction of queries for absent keys that the filter reports as possibly present.

Filter memory is the combined size of the packed bit arrays. The report lists query latency and rebuild time separately. Total time including rebuilds adds the measured query and rebuild times. The corresponding per-query average divides that total by the number of queries.
