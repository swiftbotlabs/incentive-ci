"""Adapter for opentensor/bittensor-subnet-template in IMPORT MODE: its own get_rewards() and update_scores() run, unmodified."""
import os
from dataclasses import dataclass

import numpy as np

from incentive_ci.importmode import load_file, load_method

SRC = os.environ.get("SUBNET_TEMPLATE_SRC", os.path.join(os.path.dirname(__file__), ".src"))


@dataclass
class Honest:          # answers the query correctly (query * 2)
    p: float = 1.0     # probability of answering at all (1.0 = always)


@dataclass
class Relay:           # forwards another miner's answer instead of computing its own
    target: str = "honest"


class Template:
    name = "bittensor-subnet-template (import mode)"

    def __init__(self, sample_size=50, alpha=0.1, seed=7):
        self.get_rewards = load_file(f"{SRC}/template/validator/reward.py", "template_reward").get_rewards
        self.update_scores = load_method(f"{SRC}/template/base/validator.py", "BaseValidatorNeuron.update_scores")
        self.k, self.alpha, self.seed = sample_size, alpha, seed

    def _answer(self, s, q, rng, pop):
        if isinstance(s, Relay):
            return self._answer(pop[s.target], q, rng, pop)
        return q * 2 if rng.random() < s.p else None

    def weight_rows(self, population, epochs, validators=1):
        hks = list(population)
        rows = []
        for v in range(validators):
            rng = np.random.default_rng(self.seed + v)
            me = type("Validator", (), {})()
            me.scores = np.zeros(len(hks), dtype=np.float32)
            me.config = type("C", (), {"neuron": type("N", (), {"moving_average_alpha": self.alpha})})()
            for step in range(epochs):
                uids = rng.choice(len(hks), size=min(self.k, len(hks)), replace=False)
                responses = [self._answer(population[hks[u]], step, rng, population) for u in uids]
                self.update_scores(me, self.get_rewards(None, query=step, responses=responses), uids)
            rows.append({h: float(me.scores[i]) for i, h in enumerate(hks)})
        return rows
