---
name: mujoco-rl
description: Robot simulation and reinforcement learning on a Mac with MuJoCo - MJCF generated from a config, stand test, velocity-tracking env, domain randomization, PPO training, ONNX export, actuator fitting from bench logs. Use for any sim or policy change.
---

# MuJoCo and RL

Observation layout, rates and the policy contract live in the project's env code and config.

## Traps
- Python `mujoco` API only; on macOS the viewer needs `mjpython`. Training on Apple Silicon is CPU (MJX is slow there).
- Free joint: `qvel[0:3]` is world-frame linear velocity, `qvel[3:6]` is body-frame angular velocity (= gyro).
- MJCF `timestep x decimation` must equal the policy period; assert it at env construction.
- MuJoCo refuses meshes over ~200k faces: use coarse copies for viewing.

## Rules
- MJCF is generated from config: change config, regenerate, rerun the stand test before training. Sim/CAD length mismatch = one side edited by hand.
- Obs/action layout is a firmware interface: order, scale, size and timing (e.g. gait phase used in the obs before or after advancing) are decisions. Constants shared with firmware come from config, never hand copies. A contract test replays a sim trace through the firmware code and compares every obs entry.
- Actuator model (kp, damping, armature, latency, torque limit) is UNVERIFIED until fitted from bench step/chirp logs; it then lives in config. Sim works but hardware jitters: fit latency/kp, add latency DR, lower the action scale.
- DR covers the fitted values with margin (friction, payload, kp, latency, sensor noise). Actor stays small; the critic is never exported.
- Refactors keep a fixed-seed rollout identical. Accept a policy with numbers: tracking error, falls/min under DR, peak torque, size limit; save seed, config revision, git hash, DR ranges and reward weights with each run.
