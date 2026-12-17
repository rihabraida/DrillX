"""Causal features; absent or invalid ratios are omitted, never imputed."""
from math import pi, isfinite
from statistics import mean, median, pstdev


def derived(parameters):
    p = parameters
    v, n, f, t = (p.get(k) for k in ('penetration_rate','rotation','thrust','torque'))
    out = {}
    def ratio(key, a, b, scale=1):
        if a is not None and b is not None and a >= 0 and b > 0:
            value = a / b * scale
            if isfinite(value): out[key] = value
    ratio('penetration_mm_per_rev', v, n, 1000/60)
    ratio('torque_to_thrust_m', t, f, .001)
    ratio('fuel_l_per_m', p.get('fuel_consumption'), v)
    ratio('injection_resistance_bar_min_per_l', p.get('injection_pressure'), p.get('injection_flow'))
    if n is not None and t is not None and n >= 0 and t >= 0:
        power = 2*pi*n*t/60000
        if isfinite(power): out['rotary_power_kw'] = power
    r = p.get('fluid_return')
    if r is not None and 0 <= r <= 100: out['fluid_loss_pct'] = 100-r
    return out

class FeatureEngineeringProcessor:
    requires = frozenset({'measurement'})
    provides = frozenset({'features'})
    def __init__(self, repository, window_m=2.5, rolling_keys=('penetration_rate','torque','vibration','fuel_consumption')):
        if not isfinite(window_m) or window_m <= 0: raise ValueError('Invalid depth window')
        self.repository, self.window_m, self.rolling_keys = repository, window_m, tuple(rolling_keys)
    def process(self, context):
        m = context.measurement
        p = m.parameters
        core = [p.get(k) for k in ('penetration_rate','rotation','thrust','torque')]
        context.operating_state = ('unknown' if any(x is None or x < 0 for x in core) else 'drilling' if all(x > 0 for x in core) else 'not_drilling')
        context.features.update(derived(p))
        # Prior completed intervals only; repository is scoped by machine and borehole.
        # Retrieve all prior records with the current repository contract (MVP).
        history = [r for r in self.repository.get_recent(m.machine_id,m.borehole_id,2**31-1)
                   if r.timestamp < m.timestamp and r.depth_to <= m.depth_from and r.depth_to > m.depth_from-self.window_m]
        context.features['history_count'] = float(len(history))
        for key in self.rolling_keys:
            values = [r.parameters[key] for r in history if r.parameters.get(key) is not None and r.parameters[key] >= 0]
            if values:
                context.features[f'{key}_prior_mean'] = mean(values)
                context.features[f'{key}_prior_median'] = median(values)
                if len(values)>1: context.features[f'{key}_prior_std'] = pstdev(values)
        return context
