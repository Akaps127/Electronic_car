"""M8: lightweight triage environment for reinforcement learning (Gymnasium) + rule baselines.

Same economics as M4/M7 (decisions #15, #22, #33, #37). Each step = one arriving pack after its cheap tests
(pulse + BMS when available). Action: 0 = decide now (labelling rule #33), 1 = send to a full test.
Chambers serve FIFO with deterministic duration t_eff, so the pack's own wait is known at decision time and
charged immediately; the externality (delaying later packs) is what a sequential policy can learn.
Pack attributes come from a precomputed pool (M3 + M4), so training is fast.
"""
from __future__ import annotations

import numpy as np
import gymnasium as gym
from gymnasium import spaces

FEATS = ["p_rm", "p_ru", "s05", "s50", "s95", "voi_full", "ev_now", "chem_NMC", "chem_LFP", "chem_LMO"]


class TriageEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, pool: dict, rate_per_day: float, chambers: int = 2, t_eff: float = 12.0,
                 hold_day: float = 5.5, c_full: float = 26.1, days: int = 365, scale: float = 1000.0):
        # defaults follow decisions #22 (direct test cost) and the SimPy horizon (D-09)
        super().__init__()
        self.pool, self.rate, self.k, self.t_eff = pool, rate_per_day, chambers, t_eff
        self.hold, self.c_full, self.days, self.scale = hold_day, c_full, days, scale
        self.n = len(pool["real_now"])
        self.observation_space = spaces.Box(-10, 10, shape=(len(FEATS) + 2,), dtype=np.float32)
        self.action_space = spaces.Discrete(2)

    # --- queue helpers
    def _wait_h(self):
        return max(0.0, float(self.free.min()) - self.now)

    def _obs(self):
        i = self.cur
        x = [self.pool[f][i] for f in FEATS]
        x[5] /= self.scale; x[6] /= self.scale
        backlog = float((self.free > self.now).sum() + max(0.0, (self.free.max() - self.now)) / self.t_eff)
        return np.array(x + [self._wait_h() / 240.0, backlog / 20.0], dtype=np.float32)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.now = 0.0
        self.free = np.zeros(self.k)
        self.cur = int(self.np_random.integers(self.n))
        self.tot = 0.0
        return self._obs(), {}

    def step(self, action):
        p, i = self.pool, self.cur
        r = p["real_now"][i] - p["cost_pre"][i]
        tested = False
        if action == 1:
            j = int(np.argmin(self.free))
            start = max(self.now, float(self.free[j]))
            self.free[j] = start + self.t_eff
            wait = start - self.now
            end = self.days * 24.0
            if start + self.t_eff <= end:
                r = p["real_best"][i] - p["cost_pre"][i] - self.c_full - self.hold * (wait + self.t_eff) / 24.0
            else:   # not finished within the horizon: no value realized, storage paid until the end (as SimPy, D-07)
                r = -p["cost_pre"][i] - (self.c_full if start < end else 0.0) - self.hold * (end - self.now) / 24.0
            tested = True
        self.tot += r
        self.now += float(self.np_random.exponential(24.0 / self.rate))
        self.cur = int(self.np_random.integers(self.n))
        done = self.now >= self.days * 24.0
        return self._obs(), r / self.scale, done, False, {"tested": tested, "reward_usd": r}


def rule_action(name: str, env: TriageEnv) -> int:
    p, i = env.pool, env.cur
    gain = p["voi_full"][i] - env.c_full
    if name == "P3":
        return int(gain > 0)
    if name == "P4":
        return int(gain - env.hold * (env._wait_h() + env.t_eff) / 24.0 > 0)
    if name == "NEVER":
        return 0
    if name == "P0":      # current practice: full test whenever BMS data is unavailable
        return int(p["has_bms"][i] < 0.5) if "has_bms" in p else 1
    raise ValueError(name)


def evaluate(env_fn, policy, episodes=30, seed0=1000):
    """policy: 'P3' | 'P4' | 'NEVER' | callable(obs)->action. Same seeds for all policies (CRN)."""
    out = []
    for e in range(episodes):
        env = env_fn()
        obs, _ = env.reset(seed=seed0 + e)
        done, n, nt = False, 0, 0
        while not done:
            a = rule_action(policy, env) if isinstance(policy, str) else int(policy(obs))
            obs, _, done, _, info = env.step(a)
            n += 1; nt += info["tested"]
        out.append(dict(net_per_day=env.tot / env.days, tested_share=nt / n))
    return out
