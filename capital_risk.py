"""Cash planning Monte Carlo; amounts are already in the selected display currency."""
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class CapitalRiskSettings:
    overrun: tuple = (0., 8., 20.)
    incident: tuple = (2., 5., 12.)
    incident_probability: float = 20.
    delay_probability: float = 25.
    max_delay: int = 2
    delay_cost: float = 1.

    def validate(self):
        for label, values in [('Sobrecosto', self.overrun), ('Imprevisto', self.incident)]:
            if len(values) != 3 or not all(np.isfinite(v) for v in values):
                raise ValueError(label + ': informa tres porcentajes finitos.')
            if not 0 <= values[0] <= values[1] <= values[2] <= 200:
                raise ValueError(label + ': debe cumplirse 0 ≤ mínimo ≤ probable ≤ máximo ≤ 200 %.')
        for value in [self.incident_probability, self.delay_probability]:
            if not np.isfinite(value) or not 0 <= value <= 100:
                raise ValueError('Las probabilidades deben estar entre 0 y 100 %.')
        if not np.isfinite(self.delay_cost) or not 0 <= self.delay_cost <= 50:
            raise ValueError('El costo mensual del retraso debe estar entre 0 y 50 %.')
        if not isinstance(self.max_delay, (int, np.integer)) or not 0 <= self.max_delay <= 12:
            raise ValueError('El retraso máximo debe ser un entero entre 0 y 12 meses.')


PRESETS = {
    'Controlado': CapitalRiskSettings((0., 3., 8.), (1., 3., 6.), 10., 10., 1, .5),
    'Referencia': CapitalRiskSettings(),
    'Tensión': CapitalRiskSettings((5., 18., 40.), (5., 10., 25.), 40., 50., 4, 2.),
}


def cash_risk_base(cash):
    """Use only calendar amounts; missing balances must never become scheduled cash."""
    frame = cash.copy()
    frame['_amount'] = frame[['Pendiente validado CLP', 'Referencia por validar CLP']].apply(
        pd.to_numeric, errors='coerce').sum(axis=1, min_count=1)
    frame['_month'] = pd.to_datetime(frame['_month'], errors='coerce').dt.to_period('M').dt.to_timestamp()
    included = frame['_month'].notna() & np.isfinite(frame['_amount'])
    return frame.loc[included].copy(), frame.loc[~included].copy()


def _triangular(rng, values, samples):
    left, mode, right = (v / 100 for v in values)
    return np.full(samples, left) if left == right else rng.triangular(left, mode, right, samples)


def simulate_capital(cash, settings=CapitalRiskSettings(), *, samples=5000, confidence=80, seed=20261202, sampling='random'):
    """Common cost/incident shocks, independent item delays, fixed reproducible seed.

    Funding increments are differences of cumulative quantiles. They reconcile to
    the total quantile, assuming unused funding carries forward. Pointwise coverage
    is distinct from the measured probability of covering the entire path.
    """
    settings.validate()
    if sampling not in ('random', 'latin'):
        raise ValueError('Muestreo no reconocido.')
    if not isinstance(samples, (int, np.integer)) or not 100 <= samples <= 25000:
        raise ValueError('Usa entre 100 y 25.000 simulaciones.')
    if not np.isfinite(confidence) or not 50 <= confidence <= 99:
        raise ValueError('El percentil de planificación debe estar entre 50 y 99.')
    base, excluded = cash_risk_base(cash)
    if base.empty:
        raise ValueError('No hay partidas con fecha e importe calendarizado para simular.')
    if (base['_amount'] < 0).any():
        raise ValueError('Hay importes calendarizados negativos. Revisa esos ajustes antes de simular necesidades de inversión.')
    if len(base) > 5000:
        raise ValueError('La selección supera las 5.000 partidas admitidas por esta simulación.')
    amounts = base['_amount'].to_numpy(float)
    if amounts.sum() <= 0:
        raise ValueError('La caja calendarizada de la selección debe ser mayor que cero.')
    start, last = base['_month'].min(), base['_month'].max()
    months = pd.date_range(start, last + pd.DateOffset(months=settings.max_delay), freq='MS')
    offsets = ((base['_month'].dt.year - start.year) * 12 + base['_month'].dt.month - start.month).to_numpy(int)
    rng = np.random.default_rng(seed)
    # LHS stratifies each independent input, including every item's delay.
    if sampling == 'latin':
        uniforms = latin_hypercube(samples, len(amounts) + 3, seed)
        paths = uniform_cash_paths(amounts, offsets, len(months), settings, uniforms)
    else:
        cost = _triangular(rng, settings.overrun, samples)
        incident = _triangular(rng, settings.incident, samples)
        incident *= rng.random(samples) < settings.incident_probability / 100
        paths = np.zeros((samples, len(months)), dtype=float)
        index = np.arange(samples)
        for amount, offset in zip(amounts, offsets):
            delayed = rng.random(samples) < settings.delay_probability / 100
            delay = rng.integers(1, settings.max_delay + 1, samples) * delayed if settings.max_delay else np.zeros(samples, dtype=int)
            paths[index, offset + delay] += amount * (1 + cost + incident + delay * settings.delay_cost / 100)
    return summarize_paths(paths, base, excluded, offsets, months, settings, confidence, seed, sampling)


def summarize_paths(paths, base, excluded, offsets, months, settings, confidence, seed, sampling='random'):
    amounts = base['_amount'].to_numpy(float)
    samples = len(paths)
    deterministic = np.bincount(offsets, weights=amounts, minlength=len(months))
    cumulative = paths.cumsum(axis=1)
    cumulative_plan = np.quantile(cumulative, confidence / 100, axis=0)
    funding = np.diff(np.r_[0., cumulative_plan])
    totals = paths.sum(axis=1)
    quantiles = np.quantile(paths, [.1, .5, .9], axis=0)
    monthly = pd.DataFrame({'Mes': months, 'Base calendarizada': deterministic,
        'P10 gasto mensual': quantiles[0], 'P50 gasto mensual': quantiles[1],
        'P90 gasto mensual': quantiles[2], 'Inversión propuesta': funding,
        'Inversión acumulada': cumulative_plan})
    # Small numerical tolerance handles exact zero-risk equality.
    tolerance = max(1e-8, float(totals.max()) * 1e-12)
    return dict(monthly=monthly, totals=totals, base=float(amounts.sum()),
        proposed=float(cumulative_plan[-1]), p50=float(np.median(totals)),
        p10=float(np.quantile(totals, .1)), p90=float(np.quantile(totals, .9)),
        reserve=float(cumulative_plan[-1]-amounts.sum()),
        total_coverage=float(np.mean(totals <= cumulative_plan[-1] + tolerance)),
        path_coverage=float(np.mean(np.all(cumulative <= cumulative_plan + tolerance, axis=1))),
        over_base=float(np.mean(totals > amounts.sum() + tolerance)),
        included=len(base), excluded=len(excluded),
        excluded_balance=float(pd.to_numeric(excluded.get('Saldo pendiente CLP', pd.Series(dtype=float)), errors='coerce').sum(min_count=1)),
        samples=int(samples), confidence=float(confidence), seed=int(seed), settings=asdict(settings), sampling=sampling)


def latin_hypercube(samples, dimensions, seed=20261202):
    """Exactly one jittered sample per marginal stratum, independent permutations."""
    rng = np.random.default_rng(seed)
    result = np.empty((samples, dimensions))
    for dimension in range(dimensions):
        result[:, dimension] = (rng.permutation(samples) + rng.random(samples)) / samples
    return result


def triangular_ppf(uniforms, values):
    left, mode, right = (v / 100 for v in values)
    if left == right:
        return np.full_like(uniforms, left)
    threshold = (mode - left) / (right - left)
    return np.where(uniforms < threshold,
        left + np.sqrt(uniforms * (right-left) * (mode-left)),
        right - np.sqrt((1-uniforms) * (right-left) * (right-mode)))


def uniform_cash_paths(amounts, offsets, month_count, settings, uniforms):
    """Same distributions as MC; a uniform encodes occurrence and delay length."""
    count = len(uniforms)
    cost = triangular_ppf(uniforms[:, 0], settings.overrun)
    incident = triangular_ppf(uniforms[:, 1], settings.incident)
    incident *= uniforms[:, 2] < settings.incident_probability / 100
    paths = np.zeros((count, month_count)); index = np.arange(count)
    probability = settings.delay_probability / 100
    for item, (amount, offset) in enumerate(zip(amounts, offsets)):
        u = uniforms[:, item+3]
        if settings.max_delay and probability:
            delay = np.where(u < probability, 1 + np.floor(u / probability * settings.max_delay), 0).astype(int)
        else:
            delay = np.zeros(count, dtype=int)
        paths[index, offset+delay] += amount * (1 + cost + incident + delay * settings.delay_cost / 100)
    return paths
