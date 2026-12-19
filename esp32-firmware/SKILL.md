---
name: esp32-firmware
description: Embedded C firmware for ESP32 with ESP-IDF - portable C libraries with callbacks for hardware, host unit tests (scripts/host_test.sh), timing budgets, watchdog, wire formats. Use for any firmware change.
---

# ESP32 firmware

Project libraries, pins and protocol facts live in code (`fw-common/include/`, `fw-idf/main/pins.hpp`, pin-intent `*.expected.json`), not in prose docs.

## Tools
- Host tests: `scripts/host_test.sh <dir with a Makefile 'test' target>` (retries with an older macOS SDK when linking fails).
- Target: `idf.py build`, warnings as errors; ESP-IDF v6+ `idf.py mcp-server` when the project builds on ESP-IDF.

## Rules
- Shared libraries are C11, no heap, no OS calls, `-Wall -Wextra -Werror` on host; hardware access via callbacks so the same file runs on target and in host tests.
- Wire formats: fixed-size little-endian structs with explicit layout; assert the size in a test (padding/enum traps).
- Every `src/` change comes with a test: round trip, bad CRC, truncated frame, max length, a device that does not answer
  (per-device RX timeout + resync, must not desync the others). RX pins are usually not 5 V tolerant: level shift or divider.
- Timing budgets are test rows with limits from the requirements file; print the numbers. Loop rates from config, DMA for
  every UART, watchdog -> safe state, tested with a fake clock.
- Register addresses and pins stay UNVERIFIED until checked against the datasheet. EEPROM writes and actuator motion need the engineer's go.
- The ESP-IDF project includes the library sources; it does not copy them.
