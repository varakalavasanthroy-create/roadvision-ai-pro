# Host safety replay

Build the shared reader with the same C11 host toolchain as CTest. The library is separate from the MCU binaries. Run from the repository root with the continuous dependencies installed.

```sh
cmake -S glasses/firmware_c -B build/glasses -DCMAKE_BUILD_TYPE=Release
cmake --build build/glasses --config Release
ctest --test-dir build/glasses -C Release --output-on-failure
python -m pod.bench.process_replay --out build/process.json
python scripts/ci/run_virtual_5gate_suite.py --out build/fresh-suite
```

Use a new output path for each trial. On a dedicated Linux bench only, pass `--realtime` to process_replay or `--fifo` to the continuous suite. Permission failure leaves normal scheduling active. Inspect the output `fifo` field. Linux samples allowed CPUs before starting either clock and reserves the lowest numbered CPU for inference on multi-core hosts. The writer temporarily reduces timer slack and suspends cyclic GC. Python reference counting, OS dispatch, page faults and virtual CPU preemption still apply. No VM result guarantees hard real-time operation.

## Ownership contract

One parent creates two single-writer/single-reader mappings. Only the names, capacities and startup configuration cross spawn. Frame and detection payloads never enter a queue. Each ring has three cache-line aligned slots. The producer skips the latest and pinned slots, marks a write odd, fills it and publishes matching even generations using lock-free C11 atomics. The consumer pins, rechecks publication and both generations, then validates the length and boxes in place. A race or missing publication never waits. Rejected data cannot refresh a track.

A borrowed view expires at the next poll or close. Only synchronous fusion can use it. Use `poll()` for an owned copy when retaining results. The native slot reader allocates no heap and Python reuses prebuilt detection views. Python fusion still creates scalar values and packet objects. Reference replay decodes in the worker. The RGB compatibility API copies a caller-owned frame into the input slot once and wipes the caller's array. This is not camera DMA. Stop the worker before owner teardown, release all views, wipe, close and unlink both mappings. On Windows the last closed handle releases the mapping.

## Interpreting evidence

The standard suite exercises the 60 Hz worker with deliberate stalls and 25 Hz writes. The separate probe uses generated, constant six-class ONNX heads with 60 ms stalls and 40 Hz capture and radar. It measures scheduling and fusion, not real R34 inference throughput. `fresh_vision_frames` counts changes in the exposure actually accepted by fusion. There are 400 radar slots for 250 packets. IPC P50/P95/P99 measure from prediction publication to the next successful polling read, including the wait for the 25 ms radar tick. The 35 ms freshness and 25 ms alignment checks are independent of the 10 ms link budget.

`timer` starts at the original absolute TX deadline and ends at companion return. `service` starts on entry to the sender. The watchdog observes actual arrival and source age at the receiver. Retain every late write, expiry and failed trial. Report both probes with the host, git revision and scheduler mode. Virtual results remain **VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)**. Verify the air interface, hardware watchdog and optical extinction separately.
