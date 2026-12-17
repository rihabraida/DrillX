"""Audit the search coverage and archived benchmark tables without refitting."""
import argparse
import json
from math import comb
from pathlib import Path

import numpy as np
import pandas as pd


def verify(out):
    subsets = pd.read_csv(out/'subsets.csv.gz')
    settings = json.loads((out/'settings.json').read_text())
    limits = settings['tolerances']
    computed = subsets[list(limits)].le(pd.Series(limits)).all(axis=1)
    np.testing.assert_array_equal(computed, subsets.passes)
    if subsets.duplicated(['method', 'retained']).any():
        raise ValueError('Duplicate scored subset in a method')
    for width in [1, *settings['widths']]:
        prefix = 'greedy' if width == 1 else f'beam_{width}'
        direct, fast = [subsets[subsets.method == f'{prefix}_{mode}'].set_index('retained').sort_index()
                        for mode in ['direct', 'fast']]
        pd.testing.assert_index_equal(direct.index, fast.index)
        np.testing.assert_array_equal(direct[['kept', 'passes']], fast[['kept', 'passes']])
        np.testing.assert_allclose(direct[list(limits)], fast[list(limits)], rtol=2e-8, atol=2e-10)

    certificate = subsets[subsets.method == 'variance_certificate']
    full = tuple(max(certificate.retained, key=len).split())
    n = len(full)
    skipped = np.zeros(n+1, dtype=int)
    for row in certificate.itertuples():
        if all(getattr(row, k) <= limits[k]+1e-8 for k in ('variance_ratio', 'local_p95', 'local_max')):
            continue
        # Ascending removals partition the tree; only larger IDs can be dropped next.
        kept = set(row.retained.split())
        remaining = n - 1 - max(i for i, h in enumerate(full) if h not in kept)
        for extra in range(1, min(remaining, row.n-1)+1):
            skipped[row.n-extra] += comb(remaining, extra)
    coverage = []
    for size in range(1, n+1):
        considered = certificate[certificate.n == size]
        total = comb(n,size)
        if len(considered)+skipped[size] != total:
            raise ValueError(f'Incomplete coverage for {size} holes')
        coverage.append(dict(holes=size, evaluated=len(considered), excluded_by_variance=skipped[size],
                             total=total, passing=int(considered.passes.sum())))
    for size in settings['exhaustive_sizes']:
        assert sum((subsets.method=='exhaustive') & (subsets.n==size)) == comb(n,size)
    pd.DataFrame(coverage).to_csv(out/'certificate_coverage.csv', index=False)
    return coverage


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, nargs='?', default=Path('results/silver/retrospective'))
    print(pd.DataFrame(verify(parser.parse_args().out)).to_string(index=False))
