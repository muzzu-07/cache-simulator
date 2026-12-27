# Cache Simulator

Needs Python 3 and matplotlib (`pip install matplotlib`). Tkinter ships with Python.

## GUI

Double-click `CacheSimulator.exe` (no Python needed), or run:

    python gui.py

Press **Generate traces** the first time. Then pick a trace and cache settings and press
**Run simulation** for one result, or choose a setting under **Compare** and press
**Draw comparison graph** to see miss rate, read miss rate and miss count for each value.

The .exe keeps its traces in a `traces` folder next to itself. Rebuild it with
`powershell -ExecutionPolicy Bypass -File build.ps1` (needs `pip install pyinstaller`).

## Command line

1. `python workloads.py`    creates the traces
2. `python experiments.py`  creates results.csv and graphs/
3. `python test_cache_sim.py`  quick self-check of the simulator

Run one configuration:

    python cache_sim.py --trace traces/matrix_ijk_64.txt --size 4096 --block 32 --assoc 4 --policy LRU

`--assoc 1` is direct-mapped, `--assoc 0` is fully associative.
Defaults for experiments: 4 KB, 32 B blocks, 2-way, LRU.
Size must be a multiple of block size, and the number of blocks must divide evenly into sets.

## What the numbers mean

- Reads and writes are counted separately. Writes use **write-allocate** (a write miss loads
  the block). Write-back / write-through memory traffic is not modelled.
- Many workloads write an address right after reading it, and that write always hits.
  This makes `miss_rate` look better, so `read_miss_rate` (reads only) is reported too.
- Workloads make different numbers of accesses, so compare `misses` as well as rates.
