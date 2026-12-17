"""Futoshiki Blitz solver.

Each cell keeps a bitmask of the values it can still take (bit v-1 = value v).
A work queue propagates two deductions to a fixed point:
  * a cell reduced to one value removes that value from its row and column;
  * an inequality a < b trims a to values below b's largest remaining value
    and b to values above a's smallest remaining value, so bounds travel
    through chains of empty cells;
  * a value that fits in only one cell of a row or column (a hidden
    single, found with seen-once/seen-twice bitmask folds) is placed there.
Search then branches on the undecided cell with the fewest values left
(minimum-remaining-values), trying values smallest first and copying the
mask list for each guess.  Every puzzle has a unique solution.
"""
import os
import sys

_LAYOUT = {}


def layout_for(n):
    """(peers, units) of an n x n grid, cached: each cell's row+column
    neighbours, and every row and column as a tuple of cell indices."""
    layout = _LAYOUT.get(n)
    if layout is None:
        peers = []
        for r in range(n):
            for c in range(n):
                ps = [r * n + cc for cc in range(n) if cc != c]
                ps += [rr * n + c for rr in range(n) if rr != r]
                peers.append(tuple(ps))
        units = [tuple(r * n + c for c in range(n)) for r in range(n)]
        units += [tuple(r * n + c for r in range(n)) for c in range(n)]
        layout = (peers, units)
        _LAYOUT[n] = layout
    return layout


def propagate(dom, peers, units, full, adj, seed):
    """Run queue-driven propagation in place; return False on contradiction.

    Only `seed` cells start in the queue: at the root those are the givens
    and the inequality endpoints (a full, unconstrained cell deduces
    nothing), and at a branch just the guessed cell, because the parent
    domains were already propagated to a fixed point.
    """
    stack = list(seed)
    inqueue = bytearray(len(dom))
    for i in stack:
        inqueue[i] = 1
    while True:
        while stack:
            i = stack.pop()
            inqueue[i] = 0
            m = dom[i]
            if m == 0:
                return False
            if m & (m - 1) == 0:  # single value left: evict it from peers
                for p in peers[i]:
                    pm = dom[p]
                    if pm & m:
                        if pm == m:
                            return False
                        pm &= ~m
                        if pm == 0:
                            return False
                        dom[p] = pm
                        if not inqueue[p]:
                            inqueue[p] = 1
                            stack.append(p)
            for j, i_is_smaller in adj[i]:
                jm = dom[j]
                if i_is_smaller:
                    # j must exceed i's smallest possible value
                    low = (m & -m).bit_length()  # smallest value in m
                    keep = jm & ~((1 << low) - 1)
                else:
                    # j must stay below i's largest possible value
                    high = m.bit_length()  # largest value in m
                    keep = jm & ((1 << (high - 1)) - 1)
                if keep != jm:
                    if keep == 0:
                        return False
                    dom[j] = keep
                    if not inqueue[j]:
                        inqueue[j] = 1
                        stack.append(j)
        # Hidden singles: fold each row/column into values seen once and
        # values seen twice; a value seen once must sit in its only cell.
        placed = False
        for unit in units:
            once = 0
            twice = 0
            for i in unit:
                m = dom[i]
                twice |= once & m
                once |= m
            if once != full:
                return False  # some value fits nowhere in this unit
            only = once & ~twice
            if not only:
                continue
            for i in unit:
                hit = dom[i] & only
                if hit and hit != dom[i]:
                    if hit & (hit - 1):
                        return False  # two forced values, one cell
                    dom[i] = hit
                    placed = True
                    if not inqueue[i]:
                        inqueue[i] = 1
                        stack.append(i)
        if not placed:
            return True


def solve(n, givens, ineqs):
    """Return the solved grid as a flat list of values 1..n."""
    full = (1 << n) - 1
    dom = [full] * (n * n)
    for i, v in enumerate(givens):
        if v:
            dom[i] = 1 << (v - 1)
    adj = [[] for _ in range(n * n)]
    for a, b in ineqs:  # value at a < value at b
        adj[a].append((b, True))
        adj[b].append((a, False))
    peers, units = layout_for(n)
    degree = [len(a) for a in adj]
    seed = [i for i, v in enumerate(givens) if v]
    seen = set(seed)
    for a, b in ineqs:
        for i in (a, b):
            if i not in seen:
                seen.add(i)
                seed.append(i)

    def search(dom, seed):
        if not propagate(dom, peers, units, full, adj, seed):
            return None
        # Branch on the undecided cell with fewest values (ties: most
        # inequality neighbours, which constrains the guess hardest).
        best = -1
        best_key = None
        for i, m in enumerate(dom):
            cnt = m.bit_count()
            if cnt > 1:
                key = (cnt, -degree[i])
                if best_key is None or key < best_key:
                    best_key = key
                    best = i
                    if cnt == 2 and degree[i] >= 4:
                        break
        if best < 0:
            return dom
        m = dom[best]
        while m:
            bit = m & -m
            m ^= bit
            child = dom[:]
            child[best] = bit
            got = search(child, (best,))
            if got is not None:
                return got
        return None

    solved = search(dom, seed)
    return [m.bit_length() for m in solved]


def run(data):
    """Parse one batch (bytes) and return the solved grids as text."""
    nums = list(map(int, data.split()))
    pos = 0
    t = nums[pos]
    pos += 1
    out_lines = []
    for _ in range(t):
        n = nums[pos]
        k = nums[pos + 1]
        pos += 2
        givens = nums[pos:pos + n * n]
        pos += n * n
        ineqs = []
        for _ in range(k):
            r1, c1, r2, c2 = nums[pos:pos + 4]
            pos += 4
            ineqs.append((r1 * n + c1, r2 * n + c2))
        grid = solve(n, givens, ineqs)
        for r in range(n):
            out_lines.append(" ".join(map(str, grid[r * n:(r + 1) * n])))
    return "\n".join(out_lines) + "\n"


def main():
    try:
        names = os.listdir("/input")
    except OSError:
        names = []
    if names:
        name = names[0]
        with open("/input/" + name, "rb") as fh:
            data = fh.read()
        stem = name[:-3] if name.endswith(".in") else name
        os.makedirs("/output", exist_ok=True)
        with open("/output/" + stem + ".out", "w") as fh:
            fh.write(run(data))
    else:  # local check by hand: stdin -> stdout
        sys.stdout.write(run(sys.stdin.buffer.read()))


if __name__ == "__main__":
    main()
