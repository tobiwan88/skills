---
name: esp32-firmware
description: ESP32 firmware with ESP-IDF 6 (C/C++, FreeRTOS SMP, NimBLE, UART servo buses, RISC-V PIE SIMD) - host-testable libraries, target build, static analysis, wire formats. Use for any firmware change.
---

# ESP32 firmware

Project facts (pins, protocol, layout, rates) live in the project's code and config. This skill holds what is hard to guess before you hit it.

## Build and tools
- Preview targets (e.g. esp32s31 in IDF 6.1) need `idf.py --preview set-target <chip>` / `--preview build`. Activate with `. <esp-idf>/export.sh`; if `idf.py` is not on PATH, the IDF python env lives under `~/.espressif/python_env/`.
- macOS host build fails to link with "tapi error": retry with `SDKROOT` set to an older `/Library/Developer/CommandLineTools/SDKs/MacOSX*.sdk`.
- Static analysis of target TUs: Apple clang cannot parse picolibc/ESP-IDF riscv headers; retarget the IDF `compile_commands.json` to upstream LLVM (brew `llvm`) with `-nostdinc` + explicit include paths. A TU that fails to analyze is a failure, not a pass.
- The IDF project compiles library sources by path; it never copies them.

## Traps
- NimBLE: register GATT services before `nimble_port_freertos_init` (the GATT server starts before `sync_cb`; services added there never appear). The service array needs a zero terminator. `BLE_UUID16_DECLARE` is invalid C++ — use a named `BLE_UUID16_INIT` object. `ble_gatts_notify_custom` consumes the mbuf. Default advertising interval makes macOS scans flaky; set ~62.5 ms.
- FreeRTOS: `pdMS_TO_TICKS(x)` is 0 below one tick — clamp to 1. Never spin-wait on shared state across priorities on one core (a higher-priority reader livelocks a preempted writer); use a mutex (priority inheritance) or a short critical section. ISR -> task: task notification.
- UART: the IDF 6 UART driver has no DMA mode (UHCI is a separate bulk-packet driver). On a half-duplex servo bus whose RX buffer is always enabled, RX receives every transmitted byte: consume and verify the echo before the reply. RX pins are not 5 V tolerant: divider or level shifter.
- PIE SIMD (ESP32-P4/S31, `CONFIG_SOC_CPU_HAS_PIE`): FreeRTOS enables/saves PIE state on first use (IDF >= 5.3) — never touch the CSR by hand. Pad int8 weight rows to 16 bytes; unaligned rows cost ~3x.

## Rules
- Libraries shared with host tests: no heap, no OS calls; hardware behind a small bus interface so a fake bus drives them. Prefer integration tests that run the real component on fake buses and replay simulator traces over per-function unit tests.
- Wire formats: packed fixed-size little-endian structs with a size `static_assert`; append enum values, never renumber; unknown mode -> safe state.
- Register addresses and pins stay UNVERIFIED until checked against the datasheet. EEPROM writes, torque enable and actuator motion need the engineer's go.
