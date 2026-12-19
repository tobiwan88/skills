---
name: mujoco-rl
description: Robot simulation and reinforcement learning on a Mac with MuJoCo - MJCF generated from a config, stand test, velocity-tracking env, domain randomization, PPO training, ONNX export, actuator fitting from bench logs. Use for any sim or policy change.
---

# MuJoCo and RL

Project files, observation layout and rates live in code/config (`bunny_env.py`, `rates_hz`), not in prose docs. Venv at the repo root (Python 3.12; mujoco, onnx, onnxruntime).

## Tools
- Python `mujoco` API only, no MCP; on macOS the viewer needs `mjpython`, not `python`. Training is CPU or MJX on Apple Silicon (slow); trainer choice is an open decision.

## Rules
- MJCF is generated from config: change config, regenerate, rerun the stand test before training. Sim/CAD length mismatch = one side edited by hand.
- Obs/action layout is a firmware interface: order, scale or size changes are decisions. Actions are offsets from neutral pose times a scale, sent to position actuators like the real servo.
- Actuator model (kp, damping, armature, latency, torque limit) is UNVERIFIED until fitted from bench step/chirp logs, then lives in config, not generator defaults.
  Sim works but hardware jitters: fit latency/kp, add latency DR, lower the action scale.
- DR covers the fitted values with margin (friction, payload, kp, latency, sensor noise). Actor stays small; the critic is never exported.
- Accept a policy with numbers: tracking error, falls/min under DR, peak torque, ONNX size limit. Save seed, config revision, git hash, DR ranges and reward weights with each run.
