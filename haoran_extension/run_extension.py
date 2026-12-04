"""Reproduce the frozen healthcare factor extension from packaged input panels.

Run: python run_extension.py --output results_reproduced
Stages may also be executed separately: factors, backtests, evaluate, figures.
No parameter selection is performed. All scenarios are in frozen config.json.
"""
from __future__ import annotations

from pathlib import Path
from dataclasses import replace
from datetime import datetime, timezone
import argparse
import hashlib
import json
import platform
import time

import numpy as np
import pandas as pd

from src.factor_model import FactorConfig, build_factor_inputs, compute_matched_residuals
from src.backtest import BacktestConfig, run_backtest, _universe_snapshot, _leg_rates
from src.evaluation import summarize_daily, stationary_bootstrap_paired, funding_sensitivity, risk_scale_from_unit

ROOT = Path(__file__).resolve().parent

def log(message):
    print(f'[{datetime.now(timezone.utc).strftime("%H:%M:%S UTC")}] {message}', flush=True)

def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()

def save_json(path, value):
    def default(x):
        if isinstance(x, (np.integer,np.floating)): return x.item()
        if isinstance(x, (pd.Timestamp,Path)): return str(x)
        raise TypeError(type(x).__name__)
    # NaN is encoded as null for ordinary JSON consumers.
    text = json.dumps(value, indent=2, default=default)
    text = text.replace(': NaN', ': null').replace(': Infinity', ': null').replace(': -Infinity', ': null')
    path.write_text(text, encoding='utf-8')

def verify_frozen_inputs():
    freeze = json.loads((ROOT/'validation/pre_results_freeze.json').read_text())
    for rel, expected in freeze['sha256'].items():
        if rel in ['config.json','docs/EXPERIMENT_PROTOCOL.md','inputs/manifest.json'] or rel.startswith('inputs/'):
            if digest(ROOT/rel) != expected: raise RuntimeError(f'Frozen input changed: {rel}')
    return freeze

def load_inputs():
    p = ROOT/'inputs'
    inputs = {name:pd.read_parquet(p/f'{name}.parquet') for name in
              ['returns','universe','security_master','ff5','ind12','ind49','rates','benchmarks','futures']}
    return inputs

def fit_factors(data, cfg, out):
    out.mkdir(parents=True,exist_ok=True)
    master = data['security_master'].set_index('id')['hc_group']
    fin = build_factor_inputs(data['ff5'],data['ind12'],data['ind49'],master,input_units='decimal')
    eligibility = data['universe'].pivot(index='date',columns='id',values='elig_core')
    residuals = compute_matched_residuals(data['returns'],fin,eligibility,FactorConfig(**cfg['factor']),progress=log)
    residuals.baseline.to_parquet(out/'residuals_FF5.parquet',compression='zstd')
    residuals.extension.to_parquet(out/'residuals_FF7.parquet',compression='zstd')
    save_json(out/'factor_diagnostics.json',residuals.diagnostics)
    for proxy,frame in fin.extended_by_proxy.items(): frame.to_csv(out/f'factors_{proxy}.csv',index_label='date')
    save_json(out/'residual_provenance.json',{
        'created_utc':datetime.now(timezone.utc).isoformat(),
        'config_sha256':digest(ROOT/'config.json'),
        'input_manifest_sha256':digest(ROOT/'inputs/manifest.json'),
        'factor_code_sha256':digest(ROOT/'src/factor_model.py'),
        'FF5_sha256':digest(out/'residuals_FF5.parquet'),'FF7_sha256':digest(out/'residuals_FF7.parquet')})
    log(f'Matched residuals saved: {residuals.baseline.shape}, {residuals.diagnostics["matched_valid_cells"]:,} valid cells')

def load_residuals(out):
    prov=json.loads((out/'residual_provenance.json').read_text())
    for key,path in [('config_sha256',ROOT/'config.json'),('input_manifest_sha256',ROOT/'inputs/manifest.json'),('factor_code_sha256',ROOT/'src/factor_model.py')]:
        if prov[key]!=digest(path): raise RuntimeError(f'Residual cache does not match {path.name}')
    for arm in ['FF5','FF7']:
        if prov[f'{arm}_sha256']!=digest(out/f'residuals_{arm}.parquet'):
            raise RuntimeError(f'Residual file checksum mismatch for {arm}')
    res={arm:pd.read_parquet(out/f'residuals_{arm}.parquet') for arm in ['FF5','FF7']}
    if not res['FF5'].isna().equals(res['FF7'].isna()): raise AssertionError('Unequal residual missingness')
    return res

def save_book(book,path,*,full=True,pairs=False):
    path.mkdir(parents=True,exist_ok=True)
    book.daily.to_csv(path/'daily.csv',index_label='date',float_format='%.15g')
    book.formations.to_csv(path/'formations.csv',index=False)
    if full:
        for key in ['positions','prior_positions','trades']:
            getattr(book,key).to_parquet(path/f'{key}.parquet',compression='zstd')
        book.events.to_csv(path/'execution_events.csv',index=False)
        book.signal_events.to_csv(path/'signal_events.csv',index=False)
    if pairs:
        book.pair_stats.to_parquet(path/'candidate_pairs.parquet',compression='zstd',index=False)
        book.pair_stats.loc[book.pair_stats.selected_rank.notna()].to_csv(path/'selected_pairs.csv',index=False)
    if not np.allclose(book.daily.net,book.daily.gross-book.daily.tcost-book.daily.borrow,atol=1e-13):
        raise AssertionError('Daily P&L does not reconcile')
    if not np.allclose(book.positions.iloc[-1],0): raise AssertionError('Final book not liquidated')

def stock_attribution(book, data, cfg):
    """Reconcile actual net stock P&L into static source hc_group buckets."""
    names=book.positions.columns
    days=book.daily.index
    costs=pd.DataFrame(0.0,index=days,columns=names)
    for row in book.formations.itertuples():
        snap=_universe_snapshot(data['universe'],row.formation_date)
        rates,_=_leg_rates(snap,names,row.formation_date,cfg,None)
        ds=days[(days>=row.trading_start)&(days<=row.trading_end)]
        costs.loc[ds,names]=rates.to_numpy()
    gross=book.prior_positions*data['returns'].reindex(index=days,columns=names).fillna(0)
    trading=book.trades.abs()*costs/10000
    borrow=book.prior_positions.clip(upper=0).abs().mul(book.daily.calendar_days*cfg.borrow_bp_pa/10000/cfg.borrow_day_count,axis=0)
    if not np.allclose(trading.sum(axis=1),book.daily.tcost,atol=1e-12):
        raise AssertionError('Stock trading-cost attribution does not reconcile')
    if not np.allclose(borrow.sum(axis=1),book.daily.borrow,atol=1e-12):
        raise AssertionError('Stock borrow attribution does not reconcile')
    groups=data['security_master'].set_index('id').hc_group.reindex(names).fillna('unmapped')
    result={}
    for kind,frame in [('gross',gross),('trading_cost',trading),('borrow',borrow),('net',gross-trading-borrow)]:
        for group in sorted(groups.unique()):
            result[f'{kind}__{group}']=frame.loc[:,groups.eq(group)].sum(axis=1)
    return pd.DataFrame(result,index=days)

def run_books(data,cfg,out):
    residuals=load_residuals(out/'models')
    common=residuals['FF5'].notna()
    daily_books={}
    base=BacktestConfig(**cfg['backtest'])
    for rule in ['buffer','threshold']:
        for arm in ['FF5','FF7']:
            name=f'{rule}_{arm}_unit'
            log(f'Running {name}')
            spec=replace(base,rule=rule)
            book=run_backtest(data['returns'],residuals[arm],data['universe'],config=spec,shared_eligible_mask=common)
            save_book(book,out/name,full=True,pairs=(rule=='buffer'))
            daily_books[name]=book.daily
            if rule=='buffer':
                stock_attribution(book,data,spec).to_csv(out/name/'group_attribution.csv',index_label='date',float_format='%.15g')
                log(f'Completed {name}: {len(book.formations)} formations; storing before any result comparison')
    for arm in ['FF5','FF7']:
        name=f'buffer_{arm}_risk63'
        scale=risk_scale_from_unit(daily_books[f'buffer_{arm}_unit'],window=63,target=.035,max_scale=1,return_col='gross')
        log(f'Running executed holding sizes for {name}')
        book=run_backtest(data['returns'],residuals[arm],data['universe'],config=base,shared_eligible_mask=common,decision_scale=scale)
        save_book(book,out/name,full=True)
        scale.to_csv(out/name/'decision_scale.csv',index_label='date')
        daily_books[name]=book.daily
    for scenario,params in cfg['stress_scenarios'].items():
        for arm in ['FF5','FF7']:
            name=f'buffer_{arm}_{scenario}'
            log(f'Running predeclared stress {name}')
            book=run_backtest(data['returns'],residuals[arm],data['universe'],config=replace(base,**params),shared_eligible_mask=common)
            save_book(book,out/name,full=False)
            daily_books[name]=book.daily
    save_json(out/'run_provenance.json',{
        'completed_utc':datetime.now(timezone.utc).isoformat(),
        'python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,
        'config_sha256':digest(ROOT/'config.json'),
        'input_manifest_sha256':digest(ROOT/'inputs/manifest.json'),
        'code_sha256':{str(p.relative_to(ROOT)):digest(p) for p in sorted((ROOT/'src').glob('*.py'))},
        'books':list(daily_books)})
    return daily_books

def load_books(out):
    return {p.parent.name:pd.read_csv(p,index_col='date',parse_dates=True) for p in sorted(out.glob('*/daily.csv'))}

def evaluate_books(data,cfg,out):
    books=load_books(out)
    windows={'development':(cfg['development_start'],cfg['development_end']),
             'followup':(cfg['evaluation_start'],cfg['evaluation_end'])}
    summaries=[]; years=[]; funding=[]; combined=[]; paired=[]; group_rows=[]
    repo=data['rates']['dq_usd_gc_repo_on'].astype(float)/100.0
    for name,daily in books.items():
        for period,(start,end) in windows.items():
            summaries.append({'book':name,'period':period,**summarize_daily(daily,start,end)})
        if name.endswith('_unit') or name.endswith('_risk63'):
            for year,frame in daily.groupby(daily.index.year):
                years.append({'book':name,'year':year,'partial_year':year==2026,
                              **summarize_daily(frame)})
            funded=funding_sensitivity(daily,repo,funding_spread=.01,rebate_haircut=.005,day_basis=365)
            funded.to_csv(out/name/'funding_sensitivity.csv',index_label='date')
            for period,(start,end) in windows.items():
                sub=funded.loc[start:end]
                funding.append({'book':name,'period':period,'n_days':len(sub),
                                'funding_cost_pa':sub.funding_cost.mean()*252,
                                'rebate_income_pa':sub.rebate_income.mean()*252,
                                'funding_net_carry_pa':sub.funding_net_carry.mean()*252,
                                'funded_net_pa':sub.funded_net.mean()*252,
                                'funded_vol_pa':sub.funded_net.std(ddof=1)*np.sqrt(252),
                                'funded_sharpe':sub.funded_net.mean()/sub.funded_net.std(ddof=1)*np.sqrt(252)})
        if name.endswith('_risk63'):
            joined=pd.concat({'instrument':data['futures']['fut_tr'],
                              'reference':data['benchmarks']['MSCI_World_HC_NR'],
                              'overlay_net':daily.net},axis=1).dropna().loc[cfg['evaluation_start']:cfg['evaluation_end']]
            joined['benchmark_mismatch']=joined.instrument-joined.reference
            joined['combined_active']=joined.benchmark_mismatch+joined.overlay_net
            joined.to_csv(out/name/'combined_tracking.csv',index_label='date')
            combined.append({'book':name,'n_days':len(joined),'start':str(joined.index.min().date()),'end':str(joined.index.max().date()),
                'benchmark_only_te_pa':joined.benchmark_mismatch.std(ddof=1)*np.sqrt(252),
                'overlay_vol_pa':joined.overlay_net.std(ddof=1)*np.sqrt(252),
                'combined_te_pa':joined.combined_active.std(ddof=1)*np.sqrt(252),
                'combined_mean_active_pa':joined.combined_active.mean()*252,
                'benchmark_overlay_correlation':joined.benchmark_mismatch.corr(joined.overlay_net),
                'target_te_context':.035,'target_guaranteed':False,
                'diagnostic_only':True,
                'known_source_issues':'Quarterly settlement timing; unadjusted holiday expiry; missing 2020-09-18 causes a following return-interval mismatch. Not validated tradable benchmark TE.'})
    for sizing in ['unit','risk63']:
        for period,(start,end) in windows.items():
            log(f'Paired bootstrap: buffer {sizing}, {period}')
            a=books[f'buffer_FF5_{sizing}'].net.loc[start:end]
            b=books[f'buffer_FF7_{sizing}'].net.loc[start:end]
            stat=stationary_bootstrap_paired(a,b,n_boot=cfg['statistics']['bootstrap_draws'],mean_block=cfg['statistics']['mean_block_days'],seed=cfg['statistics']['seed'])
            paired.append({'rule':'buffer','sizing':sizing,'period':period,**stat})
    for arm in ['FF5','FF7']:
        attr=pd.read_csv(out/f'buffer_{arm}_unit/group_attribution.csv',index_col='date',parse_dates=True)
        for period,(start,end) in windows.items():
            sub=attr.loc[start:end]
            for group in ['biotech','pharma','medtech','tools','services','hctech']:
                group_rows.append({'model':arm,'period':period,'group':group,
                    **{kind+'_pa':sub.get(f'{kind}__{group}',pd.Series(0.,index=sub.index)).mean()*252
                       for kind in ['gross','trading_cost','borrow','net']}})
    for filename,records in [('summary.csv',summaries),('yearly.csv',years),('funding_summary.csv',funding),
                              ('combined_tracking_summary.csv',combined),('paired_comparisons.csv',paired),('group_attribution_summary.csv',group_rows)]:
        pd.DataFrame(records).to_csv(out/filename,index=False)
    log('All fixed summary tables written')

def make_figures(out):
    from src.figures import create_figures
    create_figures(out)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=['all','factors','backtests','evaluate','figures'],default='all')
    parser.add_argument('--output',type=Path,default=Path('results_reproduced'))
    parser.add_argument('--reuse-residuals',action='store_true')
    args=parser.parse_args()
    out=args.output if args.output.is_absolute() else ROOT/args.output
    out.mkdir(parents=True,exist_ok=True)
    verify_frozen_inputs()
    cfg=json.loads((ROOT/'config.json').read_text())
    data=load_inputs() if args.stage!='figures' else None
    t=time.monotonic()
    if args.stage in ['all','factors']:
        if args.reuse_residuals:
            load_residuals(out/'models'); log('Verified existing residual cache')
        else: fit_factors(data,cfg,out/'models')
    if args.stage in ['all','backtests']: run_books(data,cfg,out)
    if args.stage in ['all','evaluate']: evaluate_books(data,cfg,out)
    if args.stage in ['all','figures']: make_figures(out)
    log(f'Stage {args.stage} complete in {time.monotonic()-t:.1f} seconds')

if __name__=='__main__': main()
