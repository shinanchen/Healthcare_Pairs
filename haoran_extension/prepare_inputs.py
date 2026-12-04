"""Copy the explicitly frozen input subset; never modify the supplied repository.

Usage: python prepare_inputs.py --repo /path/to/Healthcare_Pairs-main
The delivered package already contains these input snapshots. This command is
only needed to reconstruct the package from the same uploaded repository.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import shutil
import pandas as pd

ROOT = Path(__file__).resolve().parent

def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', type=Path, required=True)
    args = parser.parse_args()
    snap = args.repo / 'qmim_hc_snapshot_2026-10-28'
    paths = {
        'returns.parquet': 'derived/processed/ret_daily.parquet',
        'universe.parquet': 'derived/processed/universe_monthly.parquet',
        'security_master.parquet': 'derived/processed/security_master.parquet',
        'ff5.parquet': 'raw/public/french/us_ff5.parquet',
        'ind12.parquet': 'raw/public/french/us_ind12.parquet',
        'ind49.parquet': 'raw/public/french/us_ind49.parquet',
        'rates.parquet': 'derived/processed/rates_daily.parquet',
        'benchmarks.parquet': 'derived/processed/benchmark_returns_daily.parquet',
        'futures.parquet': 'derived/processed/futures_xav_daily.parquet',
    }
    dest = ROOT / 'inputs'
    dest.mkdir(exist_ok=True)
    manifest = {'prepared_utc': datetime.now(timezone.utc).isoformat(),
                'source_root_label': 'User-supplied Healthcare_Pairs-main.zip',
                'return_source_choice': 'raw daily total returns; no isolated-gap repair or other imputation',
                'files': {}}
    for output, rel in paths.items():
        source = snap / rel
        frame = pd.read_parquet(source)
        if isinstance(frame.index, pd.DatetimeIndex):
            frame = frame.loc['2000-01-03':'2026-09-30']
        elif 'date' in frame:
            frame = frame.loc[pd.to_datetime(frame['date']).between('2000-01-01', '2026-09-30')].copy()
        if output == 'ind12.parquet':
            frame = frame[['Hlth']]
        elif output == 'ind49.parquet':
            frame = frame[['Drugs', 'MedEq', 'Hlth']]
        elif output == 'benchmarks.parquet':
            frame = frame[['MSCI_World_HC_NR', 'SP500_HC_TR', 'XLV']]
        elif output == 'futures.parquet':
            frame = frame[['fut_ret', 'fut_tr', 'nr_ret', 'roll_cost_bp']]
        elif output == 'rates.parquet':
            frame = frame[['dq_usd_gc_repo_on', 'cash_rate_pa', 'rf_ff_daily']]
        if output == 'universe.parquet':
            frame['size'] = frame['mcap_usd'].ge(1e10).fillna(False).map({True:'large', False:'small_mid'})
        target = dest / output
        frame.to_parquet(target, compression='zstd')
        manifest['files'][output] = {
            'source_relative_path': str(Path('qmim_hc_snapshot_2026-10-28') / rel),
            'source_sha256': sha(source), 'sha256': sha(target),
            'rows': len(frame), 'columns': len(frame.columns),
        }
    for name in ['us_ff5', 'us_ind12', 'us_ind49']:
        source = snap / 'raw/public/french' / (name + '.prov.json')
        if source.exists(): shutil.copy2(source, dest / source.name)
    (dest / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(json.dumps({'files': len(paths), 'rows_returns': manifest['files']['returns.parquet']['rows'],
                      'total_bytes':sum(p.stat().st_size for p in dest.iterdir())}, indent=2))

if __name__ == '__main__':
    main()
