# Validation record

The goal is to separate software behaviour from the performance of a particular wearer, headset and receiver. Results below refer to this revision. No clinical or assistive-use certification is claimed.

## What was run

| Check | Observation | What it establishes |
|---|---|---|
| Python 3.12 unit tests | 56 passed | Calibration math, sensor parsing, motion gating, generated imagery, gestures and lost-input behaviour |
| Browser simulation | Default 13-point fit and five-point check passed. Three-point seat change and second check passed. | Local dashboard and model work together on generated images |
| Separate display | Board rendered all 21 positions. Operator confirmation with Space was exercised. | Target ordering and capture interaction |
| ESP32 build | Both esp32dev and esp32abs compiled for the classic ESP32 | Source compatibility with the pinned toolchain |
| Wearable, Pi and paired devices | Pending bench tests | No physical accuracy, latency, wireless reliability or compatibility result yet |

With default geometry the simulator introduces a position of 42 mm right, 18 mm up and 715 mm away. The illustrated run estimated 42 mm right, 18 mm up and 713 mm away. The synthetic camera and projection model share the same geometry. This example is a consistency check. It cannot establish real position accuracy.

## Detector comparison

The [EyeTracker test clip](https://github.com/JEOresearch/EyeTracker) contains 1,033 frames. A local CPU run used 240 evenly spaced frames and the default minimum score of 0.58. These are accepted detections. An incorrect ellipse can still be accepted. Neither this video nor the archived photographs have target coordinates in this evaluation.

| Built-in detector | Accepted frames | Median detector time in one run |
|---|---:|---:|
| Orlosky adaptation | 204 / 240 | 9.84 ms |
| Pupil ellipse | 129 / 240 | 4.31 ms |
| Glint ring | 0 / 240 | 17.14 ms |

The dark prototype photographs gave a different result. Glint ring returned 32 candidates in 66 images. Both pupil methods returned zero. The optional iris export returned 38 under its own box and confidence checks. Several images have closed or obstructed eyes. Use the detector that follows the intended feature on the actual camera. Avoid choosing a method from coverage alone.

Times depend on the computer and load. They exclude waiting for the next exposure, capture, smoothing, BLE and the display. For example, at 30 fps one camera period is about 33 ms. A five-frame moving average adds roughly two frames of lag for constant-speed motion.

## Reproduce locally

Run inside the project Python environment. The optional comparison requires a local copy of the referenced eye_test.mp4. The comparison tool writes no pictures or coordinate records.

```sh
python -m unittest discover -s tests -v
node --check web/app.js
python tools/benchmark.py path/to/eye_test.mp4 --frames 240
pio run -d firmware -e esp32dev -e esp32abs
```

## Fault coverage

The [72 troubleshooting entries](Troubleshooting.md) include operating procedures and physical limitations alongside software faults.

| Entries | Software support | Remaining verification |
|---|---|---|
| 01–08 | Setup retry, v5 profile migration, local address, session stop and dashboard watchdog | OS permissions and dependency availability |
| 09–22 | 4:3 crop, separate detector paths, score and timing readouts, camera-only preview, missing-signal suppression | Focus, field of view, glare and detector selection |
| 23–33 | Serial discovery, sensor error handling, bounded timing interpolation, slow bias adjustment at rest, I²C retry | Wiring, port identity, mounting, vibration and bias drift |
| 34–51 | Display acknowledgement, timeouts, training outlier filtering, quality diagnostics, tighter pixel limit and realignment | Screen measurements and repeatable wearer trials |
| 52–62 | Arm prerequisites, jump confirmation, jitter suppression, click cancellation, tilt anchor and button swap | Comfort and unintended clicks during natural activity |
| 63–72 | Two descriptors, timed pairing, disconnection handling, command watchdog and explicit button release | BLE receiver support, OS settings and display mapping |

## Field trial sheet

Use a separate anonymised row for each attempt, including timeouts and failed checks. Record exact display geometry and detector settings separately. Keep the trial data local.

| Trial | Condition | Median px | Worst px | Original-seat median px | Passed | Notes |
|---|---|---:|---:|---:|---|---|
| A | Seated, neutral | | | | | |
| B | Small head turns | | | | | |
| C | Lateral shift, then realign | | | | | |
| D | Height change, then realign | | | | | |
| E | Distance change, then realign | | | | | |
| F | Neutral after five minutes | | | | | |

For each receiver test both click directions, button release, a blink, loss of camera, disconnection, pause and reconnect. Report unintended clicks per minute, success rate and missed activations separately. For latency use an independent measurement of eye motion to visible cursor response. See the [experimental protocol](Blueprint.md).
