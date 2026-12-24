![EyeGaze Studio. Wearable gaze control with one camera, an MPU6050 and Bluetooth HID.](docs/overview.svg)

# EyeGaze Studio

EyeGaze Studio is a wearable gaze-control research prototype. A small camera faces the eye. An MPU6050 follows head turns. Together they let the wearer steer a pointer and select an item by tilting their head or holding a gaze.

**[Try the demo](#try-the-demo)** · **[Build the glasses](docs/Hardware.md)** · **[Calibrate](docs/Setup.md)** · **[Read the method](docs/Blueprint.md)** · **[Troubleshoot](docs/Troubleshooting.md)**

![Local dashboard showing a generated eye, its detected pupil, gaze target, orientation and estimated seat position](docs/Dashboard.png)

*Simulation with a generated eye. The pupil outline comes from the detector. Pointer output stays disabled throughout the demo.*

## Try the demo

On Windows, extract the project into a writable folder, install 64-bit Python 3.12 and double-click **Open Dashboard.cmd**. First launch installs the dependencies and runs the tests.

For a terminal on Linux or a Raspberry Pi desktop, run these commands in the project folder.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m eyegaze
```

1. Choose **Calibrate · 13 points** and allow full screen. The simulator follows each target and measures the generated pupil.
2. Wait for five new targets. Open **Calibration** to see each error, the median and the worst point.
3. In **Live monitor**, select **Simulate a seat change**, then **Realign seat**. Watch how the three extra fixations change the position estimate.
4. Compare the new errors with the original seat estimate. Choose **End session** to close the server.

## How gaze becomes a mouse report

```mermaid
flowchart TD
    E["Inward USB camera"] --> P["Pupil or reflection centre"]
    M["MPU6050"] --> B["ESP32 · 100 Hz serial stream"]
    B --> R["Gyro integration and gravity correction"]
    B --> G["Filtered tilt and return to neutral"]
    P --> N["13-point gaze mapping"]
    R --> N
    N --> H["Project gaze onto the measured screen"]
    H --> Q{"Five-point check passed?"}
    Q -->|No| T["Check fit or realign with three targets"]
    T --> H
    Q -->|Yes| S["Smooth and check fresh signals"]
    G --> A["Explicitly armed pointer"]
    S --> A
    A --> W["Windows primary display"]
    A --> L["ESP32 BLE mouse"]
```

The camera and ESP32 connect to a computer or Raspberry Pi for processing. The dashboard runs on the processor's loopback interface. A second device can receive mouse reports over Bluetooth. No network service is required during normal use.

### The calibration experiment

| Stage | What the wearer does | What Studio computes |
|---|---|---|
| **Neutral** | Face forward and hold still | Estimate gyro bias and gravity from 150 readings |
| **13 points** | Look at each dot in order | Use a one-second settling interval and up to 50 accepted frames per target by default. Fit a 2 → 32 → 16 → 2 neural network |
| **5 checks** | Fixate five unseen positions | Measure pixel errors and block output if the check fails |
| **3-point realignment** | After moving the seat, fixate three known positions | Estimate lateral shift, height and distance. Apply only after a fresh five-point check |

**What moves automatically?** The gyro updates the correction during head turns. If the wearer slides sideways, changes height or leans towards the screen, the same eye direction can point to a different pixel. The accelerometer may flag movement, but it cannot determine the new stationary position. Use **Realign seat** after moving. If the glasses slipped on the face, repeat all 13 points.

### Output options

| Route | Use | Click choices |
|---|---|---|
| Preview | Inspect tracking with no mouse input | Disabled |
| Windows | Point on the processor's primary monitor | Tilt, dwell, off |
| BLE relative | Steer by looking away from the centre, then return to stop | Tilt, off |
| BLE absolute | Map gaze to a compatible receiver's display | Tilt, dwell, off |

Use **Preview** first. On Windows press **Esc** to pause. On the Pi use **Pause output** or Ctrl+C. BOOT on the running ESP32 stops Bluetooth reports. USB carries serial traffic. Receiver support for absolute input varies.

## Research and validation

The [research notes](docs/Blueprint.md) trace the implementation to the project's two manuscripts, from image preprocessing and neural mapping to the gesture filter and HID conversion. The [test record](docs/Validation.md) separates detector coverage, software checks and outstanding wearable trials. The project is experimental. Physical accuracy, comfort, latency and device compatibility still require bench and wearer testing.

| Directory | Contents |
|---|---|
| [eyegaze](eyegaze) | Detector adapters, sensor fusion, calibration, controls and local server |
| [web](web) | Dashboard and calibration overlays |
| [firmware](firmware) | ESP32 sketches and two PlatformIO environments |
| [Target screen.html](Target%20screen.html) | Offline numbered calibration board for another display |
| [tools](tools) | Detector comparison, private model import and validation summaries |
| [tests](tests) | Automated checks that require no hardware |
| [docs](docs) | Wiring, frame design, setup, research methods, validation and fault diagnosis |

## Project team and references

The project combines wearable frame design, embedded electronics, eye tracking and interaction software. See [project roles and contribution guidance](CONTRIBUTING.md). The public demonstration uses generated imagery. Keep private recordings, model weights, subject identifiers and local logs out of contributions.

The pupil detector adapts [JEOresearch EyeTracker](https://github.com/JEOresearch/EyeTracker) under its [MIT notice](docs/JEOresearch-LICENSE.txt). The firmware design also draws on the [ESP32 BLE Mouse](https://github.com/T-vK/ESP32-BLE-Mouse), [ESP32 Air Mouse](https://github.com/n1rml/esp32_airmouse) and [BLE Combo](https://github.com/alexz006/ESP32-BLE-Combo) references. [Implementation notes and scope](docs/References.md).
