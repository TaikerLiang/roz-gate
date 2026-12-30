#!/usr/bin/env python3
"""Run one shard of redproof.py's mutants, so CI can try them on several
machines at once (#479).

    python3 tests/redproof_shard.py --shard I/N [--json out.json] [--jobs N]
    python3 tests/redproof_shard.py --partition N

Shard I of N (I from 1) is every N-th mutant of redproof.MUTANTS, in the
list's order, from the I-th. A shard is BAD on the same rows as the whole run:
a mutant of its own that a test survives, or a test that no mutant of ANY
shard proves and GUARDS does not list. `--partition N` tries no mutant: it
prints each shard's count and fails unless the N shards are disjoint and
their union is the whole list.
"""

import argparse
import sys

import redproof


def shards(n):
    return [list(range(len(redproof.MUTANTS)))[i::n] for i in range(n)]


def partition(n):
    parts, total = shards(n), len(redproof.MUTANTS)
    for i, part in enumerate(parts, 1):
        print(f"shard {i}/{n}: {len(part)} of {total} mutants")
    whole = sorted(x for part in parts for x in part) == list(range(total))
    print(f"{sum(map(len, parts))}/{total} mutants in {n} shards, " + ("exact" if whole else "BAD"))
    return 0 if whole else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shard", help="I/N: the I-th of N shards, I from 1")
    parser.add_argument("--partition", type=int, metavar="N")
    args, rest = parser.parse_known_args()
    if args.partition:
        return partition(args.partition)
    if not args.shard:
        parser.error("one of --shard I/N and --partition N is required")
    i, n = map(int, args.shard.split("/"))
    if not 1 <= i <= n:
        parser.error("--shard I/N needs 1 <= I <= N")
    mine = set(shards(n)[i - 1])
    every = redproof.MUTANTS
    print(f"shard {i}/{n}: {len(mine)} of {len(every)} mutants", flush=True)
    # a test another shard's mutant proves is not "without a mutant" here
    redproof.GUARDS = redproof.GUARDS + [
        f"{m[4]}.{test}" for x, m in enumerate(every) if x not in mine for test in m[5]
    ]
    redproof.MUTANTS = [m for x, m in enumerate(every) if x in mine]
    sys.argv[1:] = rest
    return redproof.main()


if __name__ == "__main__":
    sys.exit(main())
