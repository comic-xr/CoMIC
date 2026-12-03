"""BeliefMap reproducible synthetic landmark conflict and scheduling prototype."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.optimize import milp, Bounds, LinearConstraint

METHODS = ['BeliefMap Bayesian', 'BeliefMap optimized', 'BeliefMap greedy', 'FIFO', 'Random', 'Smallest-first', 'Uncertainty-only', 'ILP optimal']


def make_world(seed=42, n=300, changed=60, users=4, noise=0.08, epochs=12, weighted=True):
    rng = np.random.default_rng(seed)
    truth = np.zeros(n, dtype=bool)
    truth[rng.choice(n, changed, replace=False)] = True
    alpha = np.ones(n) * 2.0
    beta = np.ones(n) * 2.0
    quality = rng.uniform(0.55, 1.0, size=(epochs, users, n))
    observations = rng.random((epochs, users, n)) < np.where(truth, 0.90, 0.10)[None, None, :]
    flip = rng.random((epochs, users, n)) < noise
    observations = np.logical_xor(observations, flip)
    history = []
    for t in range(epochs):
        weights = quality[t] if weighted else np.ones((users, n))
        alpha += (weights * (~observations[t])).sum(axis=0)
        beta += (weights * observations[t]).sum(axis=0)
        belief = alpha / (alpha + beta)
        predicted = belief < 0.45
        tp = np.count_nonzero(predicted & truth)
        fp = np.count_nonzero(predicted & ~truth)
        fn = np.count_nonzero(~predicted & truth)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        history.append(dict(epoch=t+1, precision=precision, recall=recall, f1=f1,
                            stable_belief=float(belief[~truth].mean()),
                            changed_belief=float(belief[truth].mean())))

    # Bayesian posterior using observed conflict counts.
    # The prior and noise model are simulator assumptions.
    prior = 0.20

    p_changed = 0.90 * (1 - noise) + 0.10 * noise
    p_stable = 0.10 * (1 - noise) + 0.90 * noise

    p_changed = np.clip(p_changed, 1e-9, 1 - 1e-9)
    p_stable = np.clip(p_stable, 1e-9, 1 - 1e-9)

    k = observations.sum(axis=(0, 1))
    total = epochs * users

    log_odds = (
        np.log(prior / (1 - prior))
        + k * np.log(p_changed / p_stable)
        + (total - k)
        * np.log((1 - p_changed) / (1 - p_stable))
    )

    posterior = 1 / (
        1 + np.exp(-np.clip(log_odds, -60, 60))
    )

    # Only detector-selected candidates are available to the schedulers.
    candidates = np.flatnonzero(belief < 0.45)
    costs = rng.integers(180, 740, size=n)
    importance = rng.uniform(0.5, 1.5, size=n)
    affected = rng.integers(1, users + 1, size=n)
    confidence = 1 - belief
    utility = confidence * importance * (1 + 0.12 * affected)
    return dict(truth=truth, belief=belief, candidates=candidates, costs=costs,
                utility=utility, confidence=confidence, posterior=posterior, history=pd.DataFrame(history),
                coords=rng.uniform(0, 1, size=(n, 2)), seed=seed)


def schedule(world, method, budget=6000):
    ids = world['candidates']
    costs = world['costs'][ids]
    utility = world['utility'][ids]
    if len(ids) == 0:
        return np.array([], dtype=int)

    if method == 'BeliefMap Bayesian':

        probability = world['posterior'][ids]

        result = milp(
            c=-probability.astype(float),
            integrality=np.ones(len(ids)),
            bounds=Bounds(
                np.zeros(len(ids)),
                np.ones(len(ids))
            ),
            constraints=LinearConstraint(
                costs[None, :], -np.inf, budget
            ),
            options={
                'time_limit': 10.0,
                'mip_rel_gap': 0.0
            }
        )

        if result.success and result.x is not None:
            chosen = ids[result.x > 0.5]

            if world['costs'][chosen].sum() <= budget:
                return chosen

        order = np.argsort(
            -probability / costs,
            kind='stable'
        )

        selected, spent = [], 0

        for j in order:
            if spent + costs[j] <= budget:
                selected.append(ids[j])
                spent += costs[j]

        return np.asarray(selected, dtype=int)

    if method == 'BeliefMap optimized':
        confidence = world['confidence'][ids]
        probability = np.clip(
            (confidence - 0.5) / 0.5,
            0.0, 1.0
        )

        result = milp(
            c=-probability.astype(float),
            integrality=np.ones(len(ids)),
            bounds=Bounds(
                np.zeros(len(ids)),
                np.ones(len(ids))
            ),
            constraints=LinearConstraint(
                costs[None, :], -np.inf, budget
            ),
            options={'time_limit': 10.0}
        )

        if result.success and result.x is not None:
            return ids[result.x > 0.5]

        order = np.argsort(
            -probability / costs, kind='stable'
        )

        selected, spent = [], 0

        for j in order:
            if spent + costs[j] <= budget:
                selected.append(ids[j])
                spent += costs[j]

        return np.asarray(selected, dtype=int)

    if method == 'ILP optimal':
        # Optimal for the declared synthetic utility, not for ground-truth useful updates.
        result = milp(c=-utility.astype(float), integrality=np.ones(len(ids)),
                      bounds=Bounds(np.zeros(len(ids)), np.ones(len(ids))),
                      constraints=LinearConstraint(costs[None, :], -np.inf, budget),
                      options={'time_limit': 10.0})
        if result.x is not None:
            return ids[result.x > 0.5]
        method = 'BeliefMap greedy'
    if method == 'BeliefMap greedy':
        order = np.argsort(-utility / costs, kind='stable')
    elif method == 'FIFO':
        order = np.arange(len(ids))
    elif method == 'Random':
        order = np.random.default_rng(world['seed'] + budget + 999).permutation(len(ids))
    elif method == 'Smallest-first':
        order = np.argsort(costs, kind='stable')
    elif method == 'Uncertainty-only':
        order = np.argsort(-world['confidence'][ids], kind='stable')
    else:
        raise ValueError(f'Unknown method: {method}')
    selected, spent = [], 0
    for j in order:
        if spent + costs[j] <= budget:
            selected.append(ids[j])
            spent += costs[j]
    return np.asarray(selected, dtype=int)


def evaluate(world, method, budget):
    chosen = schedule(world, method, budget)
    useful = int(world['truth'][chosen].sum())
    return dict(method=method, budget=budget, selected=len(chosen), useful=useful,
                bytes_used=int(world['costs'][chosen].sum()),
                useful_recall=useful / int(world['truth'].sum()),
                synthetic_utility=float(world['utility'][chosen].sum()))


def run(seed=42, noise=0.08, users=4, weighted=True, output='results', quick=False):
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    seeds = [seed] if quick else list(range(seed, seed + 10))
    all_history, all_rows = [], []
    budgets = [2000, 4000, 6000, 8000, 12000, 18000]
    for s in seeds:
        world = make_world(seed=s, noise=noise, users=users, weighted=weighted)
        h = world['history'].copy()
        h['seed'] = s
        all_history.append(h)
        for budget in budgets:
            for method in METHODS:
                all_rows.append(dict(seed=s, **evaluate(world, method, budget)))
    history = pd.concat(all_history, ignore_index=True)
    results = pd.DataFrame(all_rows)
    history.to_csv(out / 'detection_metrics.csv', index=False)
    results.to_csv(out / 'scheduler_results.csv', index=False)
    summary = results.groupby(['method', 'budget'], as_index=False).agg(
        useful_mean=('useful', 'mean'), useful_std=('useful', 'std'),
        recall_mean=('useful_recall', 'mean'), bytes_mean=('bytes_used', 'mean'))
    summary.to_csv(out / 'scheduler_summary.csv', index=False)
    fig, ax = plt.subplots(figsize=(8, 5))
    for name, grp in history.groupby('seed'):
        if name == seeds[0]:
            ax.plot(grp.epoch, grp.stable_belief, label='Stable belief')
            ax.plot(grp.epoch, grp.changed_belief, label='Changed belief')
    ax.axhline(0.45, linestyle='--', color='gray', label='Contest threshold')
    ax.set(xlabel='Replay epoch', ylabel='Mean belief', title='Belief convergence (one seed)')
    ax.legend(); fig.tight_layout(); fig.savefig(out / 'belief_convergence.png', dpi=170); plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 5))
    hmean = history.groupby('epoch')[['precision', 'recall', 'f1']].mean()
    for col in ['precision', 'recall', 'f1']:
        ax.plot(hmean.index, hmean[col], label=col.capitalize())
    ax.set(xlabel='Replay epoch', ylabel='Score', ylim=(0, 1.05), title='Conflict detection')
    ax.legend(); fig.tight_layout(); fig.savefig(out / 'detection.png', dpi=170); plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 5))
    for method in METHODS:
        g = summary[summary.method == method]
        ax.plot(g.budget, g.recall_mean, marker='o', label=method)
    ax.set(xlabel='Budget (bytes)', ylabel='Useful-update recall', ylim=(0, 1.05),
           title='Scheduling performance vs bandwidth')
    ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(out / 'bandwidth.png', dpi=170); plt.close(fig)
    print('\nBeliefMap synthetic simulation completed')
    print(f'Seeds: {len(seeds)} | Users: {users} | Observation noise: {noise:.2f}')
    print('\nFinal-epoch detection (mean across seeds):')
    print(history[history.epoch == 12][['precision', 'recall', 'f1']].mean().round(4).to_string())
    print('\nScheduler comparison at 6000 bytes (mean across seeds):')
    print(summary[summary.budget == 6000][['method', 'useful_mean', 'recall_mean', 'bytes_mean']].round(3).to_string(index=False))
    print(f'\nSaved CSV and PNG files to {out.resolve()}')
    return history, results


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--quick', action='store_true')
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--noise', type=float, default=0.08)
    p.add_argument('--users', type=int, default=4)
    p.add_argument('--output', default='results')
    a = p.parse_args()
    run(seed=a.seed, noise=a.noise, users=a.users, output=a.output, quick=a.quick)
