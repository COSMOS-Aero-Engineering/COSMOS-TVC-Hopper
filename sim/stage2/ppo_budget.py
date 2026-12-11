"""Stage 2 PPO landing rate by training budget, on evaluation seeds kept apart from training (#296).

train     PPO on LandingEnv with N parallel envs; saves checkpoints at the given budgets.
evaluate  Counts episode outcomes for PD and for each checkpoint on the same evaluation seeds.

Training seeds: make_vec_env(seed=S) seeds env i with S+i on the first reset; later resets
continue those generators. Evaluation uses reset(seed=s) for s in EVAL_SEEDS. train refuses
any S..S+N-1 that overlaps EVAL_SEEDS.

Each checkpoint <stem>.zip has <stem>.json (condition, reward, methods, vecnormalize, timesteps)
and, for vecnorm, <stem>.vecnormalize.pkl. A checkpoint is saved at the first callback step at or
past each budget, so its weights come from the last PPO update before that step.

--method (#413) adds learning aids on top of LandingEnv, which stays unchanged. shaped, curriculum
and timeterm only change the training signal, so evaluation runs on the plain LandingEnv.
residual (PD output plus a learned correction), timeobs (elapsed fraction in the observation)
and cutoff (throttle forced to -1 below 3 mm, #437) change what the policy sees or outputs, so evaluate wraps the evaluation env the same way.

impact (#438) is a training-only reward term: a landed episode loses IMPACT_WEIGHT per m/s of its
largest pad-contact descent speed in the episode (the same value evaluate reports). --residual-scale
changes RESIDUAL_SCALE for residual and is refused without residual; the value is stored in the
checkpoint .json and evaluate uses it.

widestart (#446) is a training-only start range: every training reset draws the start height from
WIDE_HEIGHT and roll, pitch and yaw from +-WIDE_TILT (LandingEnv.reset options) instead of the
LandingEnv defaults. Evaluation keeps its own --height and --tilt. It cannot be combined with
curriculum, which sets the start height itself.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

import gymnasium as gym
import mujoco
import numpy as np

from .control import TOUCHDOWN_HEIGHT, LandingPD
from .env import LandingEnv

EVAL_SEEDS = range(1000, 1100)
OUTCOMES = ("landed", "hard_contact", "body_contact", "tipped", "out_of_bounds", "time_limit")
CONDITIONS = ("raw", "vecnorm")
# Training-only reward variants. LandingEnv itself is unchanged; evaluation counts outcomes only.
REWARDS = ("env", "timeout10")
# Learning aids (#413). residual and timeobs change the policy interface, so evaluation wraps them too.
METHODS = ("shaped", "curriculum", "residual", "timeobs", "timeterm", "cutoff", "impact", "widestart")
INTERFACE_METHODS = ("residual", "timeobs", "cutoff")
# cutoff (#437): LandingPD's 3 mm throttle cut only, applied outside the policy. Vanes are not zeroed.
CUTOFF_HEIGHT = TOUCHDOWN_HEIGHT
GAMMA = 0.99
# shaped: potential = -SHAPE_SCALE * distance to the landed state in (height, offset, speed) space.
SHAPE_SCALE = 5.
SHAPE_LENGTHS = (0.5, 0.5, 0.3)  # m, m, m/s: one unit of distance
# curriculum: start-height range (above rest height) at the first step and when the ramp ends.
CURRICULUM_START = (0.03, 0.10)
CURRICULUM_END = (0.45, 0.65)
RESIDUAL_SCALE = 0.3
# impact: reward lost per m/s of touchdown descent speed in a landed episode. 10 makes the hard-contact
# limit 0.45 m/s cost 4.5, a little under half of the +10 landing reward.
IMPACT_WEIGHT = 10.
# widestart (#446): the default start range (0.45-0.65 m, +-0.055 rad) joined with the #445 out-of-range
# evaluation range (0.65-1.0 m, +-0.11 rad), so every #445 evaluation condition is inside it.
WIDE_HEIGHT = (0.45, 1.0)
WIDE_TILT = 0.11


class TimeoutAsFailure(gym.Wrapper):
    """timeout10: the time-limit penalty is -10, the same number as a failure, instead of -5.

    It is not the same signal for PPO. SB3 treats truncation as non-terminal and bootstraps
    gamma * V(terminal_obs) (TimeLimit.truncated), while a failure is terminal. The observation
    has no elapsed time, so the value function cannot see the step-400 penalty coming.
    """

    def step(self, action):
        obs, reward, terminated, truncated, info = self.env.step(action)
        if truncated and info.get("outcome") == "time_limit":
            reward -= 5.
        return obs, reward, terminated, truncated, info


class PotentialShaping(gym.Wrapper):
    """shaped: adds F = gamma * phi(s') - phi(s) with phi = -K * distance to the landed state.

    The distance combines height above rest, horizontal offset and speed, so a faster descent is
    not rewarded without a matching drop in speed. phi is zero in a terminal state (Ng et al.
    1999), so the shaping adds the same total to any path that ends and leaves the optimal policy
    unchanged. It makes the approach visible step by step. A truncated step keeps phi(s'), since
    SB3 bootstraps V(s') there.
    """

    def potential(self, obs):
        height = obs[2] - self.env.unwrapped.airframe.rest_height
        parts = np.array([max(0., height), np.linalg.norm(obs[:2]), np.linalg.norm(obs[3:6])])
        return -SHAPE_SCALE * float(np.linalg.norm(parts / SHAPE_LENGTHS))

    def reset(self, **kwargs):
        obs, info = self.env.reset(**kwargs)
        self.phi = self.potential(obs)
        return obs, info

    def step(self, action):
        obs, reward, terminated, truncated, info = self.env.step(action)
        phi = 0. if terminated else self.potential(obs)
        reward += GAMMA * phi - self.phi
        self.phi = phi
        return obs, reward, terminated, truncated, info


class HeightCurriculum(gym.Wrapper):
    """curriculum: the first resets start low above the pad, the range grows to the real one.

    Each env counts its own steps and assumes n_envs equal workers, so progress is the share of
    the ramp (in total env steps) used so far. The last range is LandingEnv's own (0.45-0.65 m).
    Only the start height changes. Hover thrust and zero velocity stay as in LandingEnv.reset.
    """

    def __init__(self, env, n_envs=1, ramp_steps=400_000):
        super().__init__(env)
        self.n_envs, self.ramp_steps, self.seen = n_envs, ramp_steps, 0

    def reset(self, **kwargs):
        env = self.env.unwrapped
        obs, info = self.env.reset(**kwargs)
        if (kwargs.get("options") or {}).get("start", "air") == "ground":
            return obs, info
        progress = min(1., self.seen * self.n_envs / self.ramp_steps)
        low = CURRICULUM_START[0] + progress * (CURRICULUM_END[0] - CURRICULUM_START[0])
        high = CURRICULUM_START[1] + progress * (CURRICULUM_END[1] - CURRICULUM_START[1])
        env.data.qpos[2] = env.airframe.rest_height + env.np_random.uniform(low, high)
        mujoco.mj_forward(env.model, env.data)
        return env.observation(), info

    def step(self, action):
        self.seen += 1
        return self.env.step(action)


class PdResidual(gym.Wrapper):
    """residual: the executed action is LandingPD(obs) + scale * policy action (default RESIDUAL_SCALE).

    PD's touchdown throttle cut (exactly -1 below 3 mm) passes through unchanged, because the
    landing test needs the EDF speed ratio at or below 0.10 and a positive residual would hold it
    above that.
    """

    def __init__(self, env, scale=RESIDUAL_SCALE):
        super().__init__(env)
        self.pd = LandingPD(env.unwrapped.airframe)
        self.scale = scale

    def reset(self, **kwargs):
        self.last, info = self.env.reset(**kwargs)
        return self.last, info

    def step(self, action):
        base = self.pd(self.last)
        if base[4] > -1.:
            base = np.clip(base + self.scale * np.clip(action, -1., 1.), -1., 1.)
        self.last, reward, terminated, truncated, info = self.env.step(base)
        return self.last, reward, terminated, truncated, info


class TouchdownCutoff(gym.Wrapper):
    """cutoff (#437): below CUTOFF_HEIGHT above rest height the throttle command is exactly -1.

    It takes only the throttle part of LandingPD's touchdown rule: LandingPD also zeroes the vanes,
    this wrapper passes the policy's vane commands through. A policy trained without PD can then
    meet the landing test (EDF speed ratio at or below 0.10) without learning the cut itself.
    Above the height the whole policy action passes through unchanged. Without this wrapper the
    #437 cutoff checkpoints do not land (time limit on seeds 1000-1019).
    """

    def reset(self, **kwargs):
        self.last, info = self.env.reset(**kwargs)
        return self.last, info

    def step(self, action):
        action = np.array(action, dtype=np.float32)
        if self.last[2] - self.env.unwrapped.airframe.rest_height < CUTOFF_HEIGHT:
            action[4] = -1.
        self.last, reward, terminated, truncated, info = self.env.step(action)
        return self.last, reward, terminated, truncated, info


class ImpactPenalty(gym.Wrapper):
    """impact: a landed episode loses IMPACT_WEIGHT * (largest pad-contact descent speed in the episode, m/s).

    LandingEnv records that speed as impact_m_s. A hard contact already ends with -10, so only
    landings get the term: a slower landing scores higher than a faster one.
    """

    def step(self, action):
        obs, reward, terminated, truncated, info = self.env.step(action)
        if terminated and info.get("outcome") == "landed":
            reward -= IMPACT_WEIGHT * info["impact_m_s"]
        return obs, reward, terminated, truncated, info


class WideStart(gym.Wrapper):
    """widestart: training resets use the WIDE_HEIGHT and WIDE_TILT start range unless options set their own."""

    def reset(self, *, seed=None, options=None):
        options = {"height": WIDE_HEIGHT, "tilt": WIDE_TILT, **(options or {})}
        return self.env.reset(seed=seed, options=options)


class TimeoutTerminates(gym.Wrapper):
    """timeterm: a time-limit stop is reported as terminated, so SB3 does not bootstrap V(s')."""

    def step(self, action):
        obs, reward, terminated, truncated, info = self.env.step(action)
        if truncated:
            terminated, truncated = True, False
        return obs, reward, terminated, truncated, info


class ElapsedTime(gym.Wrapper):
    """timeobs: appends steps / max_steps to the observation (19 values)."""

    def __init__(self, env):
        super().__init__(env)
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, shape=(19,), dtype=np.float32)

    def stamp(self, obs):
        return np.append(obs, self.env.unwrapped.steps / self.env.unwrapped.max_steps).astype(np.float32)

    def reset(self, **kwargs):
        obs, info = self.env.reset(**kwargs)
        return self.stamp(obs), info

    def step(self, action):
        obs, reward, terminated, truncated, info = self.env.step(action)
        return self.stamp(obs), reward, terminated, truncated, info


def make_env(reward="env", methods=(), n_envs=1, ramp_steps=400_000, residual_scale=RESIDUAL_SCALE):
    """Training env. Wrapper order, inner to outer: widestart, curriculum, timeout10, impact, residual, cutoff, shaped,
    timeterm, timeobs. timeout10 sits inside timeterm so it still sees the truncation."""
    if "shaped" in methods and "timeterm" in methods:
        # timeterm would turn the truncated step into a terminal one while shaped keeps phi(s'),
        # which breaks the invariance argument of shaped.
        raise ValueError("shaped and timeterm cannot be combined.")
    if "widestart" in methods and "curriculum" in methods:
        # curriculum overwrites the start height after reset, so widestart would only widen the tilt.
        raise ValueError("widestart and curriculum cannot be combined.")
    if "residual" not in methods and residual_scale != RESIDUAL_SCALE:
        # The scale would change nothing but still be saved in the checkpoint .json.
        raise ValueError("residual_scale needs the residual method.")
    env = LandingEnv()
    if "widestart" in methods:
        env = WideStart(env)
    if "curriculum" in methods:
        env = HeightCurriculum(env, n_envs, ramp_steps)
    if reward == "timeout10":
        env = TimeoutAsFailure(env)
    if "impact" in methods:
        env = ImpactPenalty(env)
    if "residual" in methods:
        env = PdResidual(env, residual_scale)
    if "cutoff" in methods:
        env = TouchdownCutoff(env)
    if "shaped" in methods:
        env = PotentialShaping(env)
    if "timeterm" in methods:
        env = TimeoutTerminates(env)
    if "timeobs" in methods:
        env = ElapsedTime(env)
    return env


def make_eval_env(methods=(), residual_scale=RESIDUAL_SCALE):
    """Evaluation env: the plain LandingEnv plus only the wrappers that change the policy interface."""
    env = LandingEnv()
    if "residual" in methods:
        env = PdResidual(env, residual_scale)
    if "cutoff" in methods:
        env = TouchdownCutoff(env)
    if "timeobs" in methods:
        env = ElapsedTime(env)
    return env


def train(args):
    import torch
    from stable_baselines3 import PPO
    from stable_baselines3.common.callbacks import BaseCallback
    from stable_baselines3.common.env_util import make_vec_env
    from stable_baselines3.common.vec_env import SubprocVecEnv, VecNormalize

    torch.set_num_threads(args.threads)
    if args.seed <= max(EVAL_SEEDS) and args.seed + args.envs - 1 >= min(EVAL_SEEDS):
        raise SystemExit("Training seeds overlap the evaluation seeds.")
    budgets = sorted(set(args.budgets))
    methods = tuple(args.method)
    venv = make_vec_env(make_env, n_envs=args.envs, seed=args.seed, vec_env_cls=SubprocVecEnv,
                        env_kwargs={"reward": args.reward, "methods": methods, "n_envs": args.envs,
                                    "ramp_steps": args.ramp_steps, "residual_scale": args.residual_scale})
    if args.condition == "vecnorm":
        venv = VecNormalize(venv, norm_obs=True, norm_reward=True, gamma=0.99)
    args.out.mkdir(parents=True, exist_ok=True)
    model = PPO("MlpPolicy", venv, n_steps=args.n_steps, batch_size=args.batch, device="cpu",
                seed=args.seed, verbose=0)

    class Checkpoints(BaseCallback):
        def __init__(self):
            super().__init__()
            self.pending = list(budgets)

        def _on_step(self):
            while self.pending and self.num_timesteps >= self.pending[0]:
                budget = self.pending.pop(0)
                scale = [] if args.residual_scale == RESIDUAL_SCALE else [f"r{args.residual_scale:g}"]
                tag = "-".join([args.condition, *([] if args.reward == "env" else [args.reward]), *methods, *scale])
                stem = args.out / f"ppo-{tag}-s{args.seed}-{budget}"
                self.model.save(str(stem) + ".zip")
                if args.condition == "vecnorm":
                    self.model.get_env().save(str(stem) + ".vecnormalize.pkl")
                Path(str(stem) + ".json").write_text(json.dumps({
                    "condition": args.condition, "reward": args.reward, "methods": list(methods),
                    "seed": args.seed, "residual_scale": args.residual_scale,
                    "envs": args.envs, "vecnormalize": args.condition == "vecnorm",
                    "budget": budget, "timesteps": self.num_timesteps}), encoding="utf-8")
                print(json.dumps({"saved": str(stem) + ".zip", "timesteps": self.num_timesteps}), flush=True)
            return True

    model.learn(total_timesteps=budgets[-1], callback=Checkpoints())
    venv.close()


def load_ppo(path):
    from stable_baselines3 import PPO
    from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize

    path = Path(path)
    stem = Path(str(path)[:-4]) if path.suffix == ".zip" else path
    model = PPO.load(str(stem) + ".zip", device="cpu")
    stats = Path(str(stem) + ".vecnormalize.pkl")
    meta_path = Path(str(stem) + ".json")
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    declared = meta.get("vecnormalize")
    methods = tuple(m for m in meta.get("methods", ()) if m in INTERFACE_METHODS)
    # Checkpoints from before #438 have no residual_scale and were trained with 0.3.
    scale = meta.get("residual_scale", RESIDUAL_SCALE)
    if declared and not stats.exists():
        raise FileNotFoundError(f"{meta_path.name} says VecNormalize but {stats.name} is missing")
    if declared is False and stats.exists():
        raise ValueError(f"{meta_path.name} says raw observations but {stats.name} exists")
    normalize = None
    if stats.exists():
        vn = VecNormalize.load(str(stats), DummyVecEnv([lambda: make_eval_env(methods, scale)]))
        vn.training = False
        vn.norm_reward = False
        normalize = vn.normalize_obs

    def policy(obs):
        o = obs if normalize is None else normalize(obs[None])[0]
        return model.predict(o, deterministic=True)[0]
    policy.methods = methods
    policy.residual_scale = scale
    return policy


def evaluate_policy(policy, seeds, options=None):
    env = make_eval_env(getattr(policy, "methods", ()), getattr(policy, "residual_scale", RESIDUAL_SCALE))
    counts, impacts, times = Counter(), [], []
    try:
        for seed in seeds:
            obs, _ = env.reset(seed=seed, options=options)
            while True:
                obs, _, terminated, truncated, info = env.step(policy(obs))
                if terminated or truncated:
                    break
            counts[info["outcome"]] += 1
            if info["outcome"] == "landed":
                impacts.append(info["impact_m_s"])
                times.append(info["time_s"])
    finally:
        env.close()
    row = {name: counts.get(name, 0) for name in OUTCOMES}
    row["episodes"] = len(seeds)
    row["landed_impact_max_m_s"] = float(max(impacts)) if impacts else None
    row["landed_time_mean_s"] = float(np.mean(times)) if times else None
    return row


def evaluate(args):
    seeds = list(EVAL_SEEDS)[:args.episodes]
    options = {"height": tuple(args.height), "tilt": args.tilt}
    rows = []
    if not args.skip_pd:
        env = LandingEnv()
        rows.append({"policy": "pd", **evaluate_policy(LandingPD(env.airframe), seeds, options)})
        env.close()
    for path in args.models:
        policy = load_ppo(path)
        # --without drops evaluation wrappers the checkpoint asks for, e.g. to see cutoff's share (#437).
        policy.methods = tuple(m for m in policy.methods if m not in args.without)
        rows.append({"policy": str(path), "methods": list(policy.methods), **evaluate_policy(policy, seeds, options)})
    for row in rows:
        print(json.dumps(row), flush=True)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"eval_seeds": [seeds[0], seeds[-1]], "start": options, "rows": rows}, indent=1),
                             encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    t = commands.add_parser("train")
    t.add_argument("--condition", choices=CONDITIONS, default="raw")
    t.add_argument("--reward", choices=REWARDS, default="env")
    t.add_argument("--method", choices=METHODS, nargs="*", default=[])
    t.add_argument("--ramp-steps", type=int, default=400_000)
    t.add_argument("--residual-scale", type=float, default=RESIDUAL_SCALE)
    t.add_argument("--seed", type=int, default=41)
    t.add_argument("--envs", type=int, default=8)
    t.add_argument("--threads", type=int, default=2)
    t.add_argument("--n-steps", type=int, default=512)
    t.add_argument("--batch", type=int, default=256)
    t.add_argument("--budgets", type=int, nargs="+", default=[250_000, 500_000, 1_000_000])
    t.add_argument("--out", type=Path, required=True)
    e = commands.add_parser("evaluate")
    e.add_argument("models", type=Path, nargs="*")
    e.add_argument("--episodes", type=int, default=len(EVAL_SEEDS))
    e.add_argument("--skip-pd", action="store_true")
    e.add_argument("--without", choices=INTERFACE_METHODS, nargs="+", default=[],
                   help="evaluate without these wrappers even if the checkpoint was trained with them")
    e.add_argument("--json", type=Path)
    # #438: starts outside the default range (LandingEnv.reset options). Defaults reproduce the table.
    e.add_argument("--height", type=float, nargs=2, default=[0.45, 0.65], metavar=("LOW", "HIGH"))
    e.add_argument("--tilt", type=float, default=0.055)
    args = parser.parse_args()
    if args.command == "train":
        train(args)
    else:
        if not 1 <= args.episodes <= len(EVAL_SEEDS):
            parser.error(f"--episodes must be in [1,{len(EVAL_SEEDS)}]")
        evaluate(args)


if __name__ == "__main__":
    main()
