"""Runs real programs and records every memory access into trace files."""
import os
import random
import sys

trace = []


def read(address):
    trace.append(f"R {address:#x}")


def write(address):
    trace.append(f"W {address:#x}")


def matrix(n, order):
    A = [[i + j for j in range(n)] for i in range(n)]
    B = [[i - j for j in range(n)] for i in range(n)]
    C = [[0] * n for _ in range(n)]
    base_a, base_b, base_c = 0x100000, 0x200000, 0x300000
    addr = lambda base, i, j: base + (i * n + j) * 4

    if order == "ijk":
        for i in range(n):
            for j in range(n):
                total = 0
                for k in range(n):
                    read(addr(base_a, i, k))
                    read(addr(base_b, k, j))
                    total += A[i][k] * B[k][j]
                C[i][j] = total
                write(addr(base_c, i, j))
    else:  # ikj
        for i in range(n):
            for k in range(n):
                read(addr(base_a, i, k))
                value = A[i][k]
                for j in range(n):
                    read(addr(base_b, k, j))
                    read(addr(base_c, i, j))
                    C[i][j] += value * B[k][j]
                    write(addr(base_c, i, j))


def array_traversal(n):
    data = list(range(n))
    # 4 passes: with a 4 KB cache, n=1000 (4 KB of data) fits, so passes 2-4 hit
    # (temporal locality); n=4000 (16 KB) does not fit, so every pass misses again
    for _ in range(4):
        for i in range(n):
            read(0x100000 + i * 4)
            data[i] += 1
            write(0x100000 + i * 4)


def linked_list_traversal(n):
    order = list(range(n))
    random.Random(1).shuffle(order)            # nodes are scattered in memory
    address = [0x200000 + slot * 16 for slot in order]   # 16 bytes per node
    value = list(range(n))
    for _ in range(4):
        node = 0
        while node < n:
            read(address[node])                # read value
            value[node] += 1
            write(address[node])
            read(address[node] + 8)            # read next pointer
            node += 1


def search(n, kind):
    data = list(range(0, n * 2, 2))            # sorted array
    rng = random.Random(1)
    targets = [rng.choice(data) for _ in range(100)]   # same targets for both

    def get(i):
        read(0x100000 + i * 4)
        return data[i]

    for t in targets:
        if kind == "linear":
            for i in range(n):
                if get(i) == t:
                    break
        else:
            low, high = 0, n - 1
            while low <= high:
                mid = (low + high) // 2
                v = get(mid)
                if v == t:
                    break
                if v < t:
                    low = mid + 1
                else:
                    high = mid - 1


WORKLOADS = {
    "matrix_ijk": (lambda n: matrix(n, "ijk"), [32, 64]),
    "matrix_ikj": (lambda n: matrix(n, "ikj"), [32, 64]),
    "array": (array_traversal, [1000, 4000]),
    "linked_list": (linked_list_traversal, [1000, 4000]),
    "linear_search": (lambda n: search(n, "linear"), [1000, 4000]),
    "binary_search": (lambda n: search(n, "binary"), [1000, 4000]),
}

# the packaged .exe keeps its traces next to itself, not in its temporary unpack folder
TRACE_DIR = os.path.join(os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__)), "traces")


def generate_traces(log=print):
    os.makedirs(TRACE_DIR, exist_ok=True)
    for name, (run, sizes) in WORKLOADS.items():
        for n in sizes:
            trace.clear()
            run(n)
            with open(os.path.join(TRACE_DIR, f"{name}_{n}.txt"), "w") as f:
                f.write("\n".join(trace) + "\n")
            log(f"{name} n={n}: {len(trace)} accesses")


if __name__ == "__main__":
    generate_traces()
