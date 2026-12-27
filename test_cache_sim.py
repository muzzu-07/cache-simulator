"""Quick self-check:  python test_cache_sim.py"""
from cache_sim import simulate, check_config

R, W = "R", "W"

# 2 sets of 1 block (direct-mapped, 64 B cache, 32 B blocks): 0x00 and 0x40 share set 0
r = simulate([(R, 0x00), (R, 0x40), (R, 0x00)], 64, 32, 1)
assert (r["hits"], r["misses"]) == (0, 3), r

# same pattern, fully associative: the third access hits
assert simulate([(R, 0x00), (R, 0x40), (R, 0x00)], 64, 32, 0)["hits"] == 1

# LRU keeps the recently used block, FIFO evicts it (1 set, 2 ways)
pattern = [(R, 0x00), (R, 0x20), (R, 0x00), (R, 0x40), (R, 0x00)]
assert simulate(pattern, 64, 32, 0, "LRU")["hits"] == 2
assert simulate(pattern, 64, 32, 0, "FIFO")["hits"] == 1

# read/write split: write after read of the same address is a hit, not a read hit
r = simulate([(R, 0x00), (W, 0x00)], 64, 32, 1)
assert (r["read_misses"], r["write_misses"], r["read_miss_rate"], r["miss_rate"]) == (1, 0, 1.0, 0.5), r

# empty trace no longer divides by zero
assert simulate([], 64, 32, 1)["miss_rate"] == 0.0

# impossible shapes raise ValueError instead of crashing
for bad in [(256, 64, 8), (100, 32, 1), (0, 32, 1), (192, 32, 4), (64, 32, -1)]:
    try:
        check_config(*bad)
    except ValueError:
        pass
    else:
        raise AssertionError(f"{bad} should be rejected")

print("all checks passed")
