"""Execute compensated commands on complete held-out trajectories."""

import numpy as np

from robot_testbed.simulation.kinematics import fk, make_geometry
from robot_testbed.simulation.model import scenario_for
from robot_testbed.simulation.plant import simulate_commands

from .model import metrics


def execute_trajectory(seed, commands, profile="L2", *, dynamic, dt, load):
    scenario = scenario_for(profile)
    state = simulate_commands(seed, commands, scenario.transmission,
                              dynamic=dynamic, dt=dt, load=load)
    return fk(state["q_true"], make_geometry(seed, scenario.geometry))


def replay_compensation(seed, offsets, trajectories, fk, execute):
    """Restart the plant per trajectory and preserve all samples and their order."""
    if not trajectories or any(path.split != "test" for path in trajectories):
        raise ValueError("Compensation requires complete test trajectories")

    reached, targets, dynamic = [], [], []
    by_trajectory = {}
    for path in trajectories:
        # FK(q - b + b) = FK(q) in the fitted model, on the same IK branch.
        goal = fk(path.commands)
        physical = execute(seed, path.commands - offsets, profile="L2",
                           dynamic=path.dynamic, dt=path.dt, load=path.load)
        by_trajectory[path.group] = metrics(physical, goal)
        targets.append(goal)
        reached.append(physical)
        dynamic.extend([path.dynamic] * len(goal))

    physical, goal = np.concatenate(reached), np.concatenate(targets)
    is_dynamic = np.array(dynamic, dtype=bool)
    by_mode = {
        mode: metrics(physical[mask], goal[mask])
        for mode, mask in (("dynamic", is_dynamic), ("quasistatic", ~is_dynamic))
        if mask.any()
    }
    return metrics(physical, goal), by_trajectory, by_mode
