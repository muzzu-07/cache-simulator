"""Simple configurable cache simulator.

Writes use write-allocate: a write miss loads the block like a read miss.
Write-back / write-through traffic to memory is not modelled.
"""
import argparse
import random


def check_config(size, block, assoc):
    """Raises ValueError with a readable message if the cache shape is impossible."""
    if size <= 0 or block <= 0:
        raise ValueError("size and block must be positive")
    if size % block:
        raise ValueError(f"size {size} is not a multiple of block {block}")
    blocks = size // block
    if assoc < 0:
        raise ValueError("assoc must be 0 (fully associative) or more")
    if assoc > blocks:
        raise ValueError(f"assoc {assoc} is larger than the number of blocks ({blocks})")
    if assoc and blocks % assoc:
        raise ValueError(f"{blocks} blocks cannot be split into {assoc}-way sets")


def simulate(trace, size, block, assoc, policy="LRU"):
    """trace: list of (op, address), op is 'R' or 'W'.
    size and block are in bytes. assoc: 1 = direct-mapped, 0 = fully associative."""
    check_config(size, block, assoc)
    blocks = size // block
    if assoc == 0:
        assoc = blocks
    num_sets = blocks // assoc
    sets = [dict() for _ in range(num_sets)]   # each dict keeps tags, oldest first
    rng = random.Random(1)                     # fixed seed = same result every run
    hits = {"R": 0, "W": 0}
    count = {"R": 0, "W": 0}

    for op, address in trace:
        count[op] += 1
        block_number = address // block        # removes the offset
        index = block_number % num_sets        # which set
        tag = block_number // num_sets         # which block inside that set
        s = sets[index]

        if tag in s:
            hits[op] += 1
            if policy == "LRU":                # move to newest position
                del s[tag]
                s[tag] = True
        else:
            if len(s) == assoc:                # set is full, remove one
                if policy == "RANDOM":
                    victim = rng.choice(list(s))
                else:                          # LRU and FIFO remove the oldest
                    victim = next(iter(s))
                del s[victim]
            s[tag] = True

    rate = lambda part, whole: round(part / whole, 4) if whole else 0.0
    total, total_hits = len(trace), hits["R"] + hits["W"]
    reads, writes = count["R"], count["W"]
    return {"accesses": total, "hits": total_hits, "misses": total - total_hits,
            "hit_rate": rate(total_hits, total), "miss_rate": rate(total - total_hits, total),
            # a write right after a read of the same address always hits, which
            # flatters miss_rate; read_miss_rate leaves those writes out
            "reads": reads, "read_misses": reads - hits["R"],
            "read_miss_rate": rate(reads - hits["R"], reads),
            "writes": writes, "write_misses": writes - hits["W"]}


def load_trace(filename):
    """Each line looks like: R 0x1000  (blank lines are skipped)."""
    trace = []
    with open(filename) as f:
        for number, line in enumerate(f, 1):
            parts = line.split()
            if not parts:
                continue
            if len(parts) != 2 or parts[0] not in ("R", "W"):
                raise ValueError(f"{filename} line {number}: expected 'R 0x...' or 'W 0x...'")
            trace.append((parts[0], int(parts[1], 16)))
    return trace


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--trace", required=True)
    p.add_argument("--size", type=int, default=4096, help="cache size in bytes")
    p.add_argument("--block", type=int, default=32, help="block size in bytes")
    p.add_argument("--assoc", type=int, default=2, help="1=direct, 0=fully associative")
    p.add_argument("--policy", choices=["LRU", "FIFO", "RANDOM"], default="LRU")
    a = p.parse_args()
    try:
        result = simulate(load_trace(a.trace), a.size, a.block, a.assoc, a.policy)
    except (ValueError, OSError) as e:
        p.error(str(e))
    for name, value in result.items():
        print(f"{name}: {value}")
