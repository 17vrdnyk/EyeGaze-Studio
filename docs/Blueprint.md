# From the two manuscripts to EyeGaze Studio 6

The design question is whether the same inward camera and MPU6050 can support head movement while preserving the papers’ gaze calibration, tilt clicks and mouse interface. This edition keeps those two sensors. It estimates rotations continuously, treats a possible seat change as a reason to pause and uses known screen fixations to estimate the new position. It needs an ESP32 and a processing computer or Pi.

## What came from the project

The labels below refer to the project manuscripts, which are excluded from this distribution. Page numbers refer to the PDF pages. The documents describe the same research project. Their performance figures are prior claims and require a new experiment for this build.

- **S** — *Real-Time Eye-Tracking with Gesture Control for Accessible Human–Computer Interaction*, Springer-format manuscript, 16 pages.
- **E** — *Eye-Tracking System for Gaze-Based Human-computer Interaction*, conference-format manuscript, 12 pages.
- **Prototype** — eyeprototype3.zip. The applications, image experiments, motion tests and exported weights are separate development artifacts. This edition replaces the runtime with one package and leaves the original archive intact. The archive's BCI experiments and Hailo conversion tools are outside the glasses control path.

| Source | Implementation | Decision |
|---|---|---|
| S pp. 5–7, Figs. 1–4 · E pp. 4–5, Figs. 1–3 | firmware/EyeIMU, eyegaze/cameras.py, stream.py | C270 or other inward USB camera plus ESP32 and MPU6050. Processing and dashboard run locally on a computer or Pi. No outward camera, printed tags or second eye camera. |
| S pp. 7–10, Figs. 5–7 · E pp. 5–8, Listing 1 and Algorithms 1–3 | vision.py, stream.py, fit.py | Configurable mirroring and brightness, low-light gain, 640 × 480 preprocessing, 13 supervised points, three dense layers, Min–Max scaling and five-frame smoothing. |
| S §§6–7 · E §§VI–VII | imu.py, motion.py, studio.py | Separate orientation and gesture paths operating on the same samples. Preserved filter state, baseline, peak, timing, jerk limits and cooldown. Added roll confirmation and tracking-loss checks. |
| S pp. 13–14 · E pp. 10–11 | control.py, motion.py, MouseLink.h | Windows local cursor or BLE mouse with actual HID descriptors and button release. Coordinates are encoded according to the selected descriptor. USB is a serial link. |
| S §§8–9 · E §§VIII–IX | studio.py, tools/summarize.py, tests | Independent check targets, local logs and a repeatable evaluation. Both conclusions place spatial tracking in future work. The re-alignment method below is a new experiment. |

**Detector choice.** The manuscripts describe FPGA-emulated pupil inference. The archive export checked by tools/import_iris.py predicts iris boxes. The default detector adapts [JEOresearch EyeTracker](https://github.com/JEOresearch/EyeTracker) with a 4:3 centre crop, a vectorised patch search, three local thresholds, contour refinement and a boundary contrast check. The alternative pupil detector fits a dark ellipse and tests the contrast across its rim. The optional ring detector tracks a cluster of five or six glints in the prototype’s dark captures. The ONNX option uses an iris box centre. Each has a different relationship with eye rotation. Switch only between calibrations. The detection score is a quality heuristic. A stationary glint pattern can look clear and still provide too little motion for calibration. Inspect the crosshair at the four corners.

**Simulation.** A synthetic camera pattern is drawn from seat geometry, eye direction and simulated head rotation. A built-in detector estimates the feature from rendered pixels. The simulator substitutes Orlosky for the optional ONNX model. Device output is blocked.

## The computation

### 1 · Observe the eye and head

On connection, hold a neutral pose facing squarely towards the screen. Use 150 stationary samples for mean gyro bias and the gravity reference. Each new gyro sample updates a rotation matrix R from current head axes to initial screen-aligned axes. A gentle gravity correction near 1 g restrains pitch and roll. There is no absolute yaw reference. A reset or large timing gap invalidates the fit. The camera and IMU are matched by host reception time with interpolation where possible. USB and camera exposure delays remain sources of error during quick turns. A configurable camera delay shifts the lookup time backward. After two seconds near rest the filter adapts small gyro bias changes slowly. Very slow true yaw can still be confused with bias.

Use millimetres. The screen centre is the origin, +X is right, +Y down and +Z forward. The eye starts at (X₀, Y₀, −D₀). Screen width and height are W and H. A target (u,v) has physical coordinates T = ((u−0.5)W, (v−0.5)H, 0). The optional vector L = (0, −pivotUp, pivotForward) accounts for the eye moving around an approximate neck pivot. The turn offset is d = RL − L. Both pivot settings default to zero.

### 2 · Fit the published grid

| Row v | Target numbers | Horizontal u |
|---|---|---|
| 0 | 1, 2, 3 | 0, 0.5, 1 |
| 0.25 | 4, 5 | 0.25, 0.75 |
| 0.5 | 6, 7, 8 | 0, 0.5, 1 |
| 0.75 | 9, 10 | 0.25, 0.75 |
| 1 | 11, 12, 13 | 0, 0.5, 1 |

For each target, wait for display acknowledgement, settle for one second and collect 50 consecutive valid samples by default. Missing measurements restart the sample window. Unstable windows slide until stable or a 30-second target deadline. The resulting 13 samples for training are means after rejecting isolated training outliers, so the nominal 650 raw samples cover only 13 distinct positions.

For each accepted frame, rotate the known fixation ray into the head frame using q = Rᵀ(T − (X₀,Y₀,−D₀) − d). Its training label is 0.5 + ((X₀,Y₀) + D₀ q.xy/q.z) / (W,H), with component-wise division. This removes the current turn from the training target. A stationary head with R = I yields the paper’s original target. The seat must remain fixed throughout.

The model scales eye coordinates by training Min–Max ranges with epsilon 10⁻⁸. Layers are 2 → 32 ReLU → 16 ReLU → 2 linear. A least-squares affine initial fit provides a starting point. Full-batch Adam minimises mean squared error for at most 500 updates. Inadequate eye travel, near-collinear samples and high final loss are rejected. The model lives in memory for this session.

### 3 · Project the live gaze ray

Convert the predicted reference coordinates back to a head-relative direction, rotate it through R and divide the resulting X and Y components by Z to get slopes s. Given the most recently accepted seat (X,Y,D), the screen hit in millimetres is

```
hit.xy = (X,Y) + d.xy + (D − d.z) s
(u,v)  = (0.5,0.5) + hit.xy / (W,H)
```

Invalid features, extreme extrapolation, rays facing away and off-screen hits suppress output and clear the smoothing window. A stable sequence of on-screen points is averaged. Clicks remain optional.

### 4 · Recover the seat after translation

At rest, two different positions with the same eye direction and orientation can produce identical camera and IMU measurements. A constant horizontal shift moves the true screen intersection by that same amount. The accelerometer cannot distinguish the two stationary endpoints. Double integration is highly sensitive to bias and tilt errors. For example, a constant residual of 0.01 m/s² alone produces 0.5 m of error over 10 seconds. See [Woodman, An introduction to inertial navigation](https://www.cl.cam.ac.uk/techreports/UCAM-CL-TR-696.html).

The movement guard accumulates evidence of residual acceleration above 0.09 g at angular rates below 32°/s, with six hits required by default. This is a warning. It can miss slow shifts and flag normal movements. With the seat still again, select **Realign seat**. The three known targets are (0.15,0.22), (0.85,0.22) and (0.50,0.82). Their horizontal and vertical equations are stacked into six equations for three unknowns.

```
[1 0 sx] [X Y D]ᵀ = Tx − dx + dz sx
[0 1 sy] [X Y D]ᵀ = Ty − dy + dz sy
```

Least squares rejects poorly separated directions, distances outside (180,2200) mm, lateral offsets over 800 mm in magnitude and residual RMS over 18 mm per component. The candidate is an **effective eye position** under the learned model. Gaze bias, mount slip, pivot error and yaw drift can all bias it. Only a passing check commits it. A large move beyond the calibrated range calls for fresh measurements and all 13 targets.

### 5 · Validate before moving a pointer

Five distinct points outside the training and realignment sets test the mapping. They use a 0.65-second settling interval and up to 15 valid samples each. The current prototype gate is median error ≤ 4% and maximum error ≤ 8% of the display diagonal. At 1920 × 1080 these are about 88 px and 176 px. They are coarse operating thresholds chosen for this build. Passing alone cannot establish small-icon accuracy. Measurements use the steady target means, so the check does not estimate frame-to-frame precision or external pointer latency. The optional maximum target error adds a stricter pixel cap to the worst-point gate. Zero selects the automatic gate.

## Gestures and device link

- **Tilt.** At 100 Hz the acceleration path subtracts baseline and applies a second-order Butterworth prototype transformed into a 0.5–3 Hz bandpass. The noise threshold is the larger of 0.025 g and the configured multiplier times the norm of 1.5 baseline standard deviations. Lateral dominance, peak fall below 55%, jerk and minimum duration screen a candidate. Its sign must match the roll direction. Defaults require a 12° tilt, return inside 4° within 1.8 s, final gaze within 85 pixels and at least 400 ms cooldown. Negative roll requests left click and positive roll requests right click. The signed roll check helps separate overlapping acceleration ranges. Test both directions with the actual mounting.
- **Dwell.** This option requests one left click after a stable hold. Moving away releases the latch. Available for Windows and BLE absolute. The relative receiver position cannot be inferred from mouse deltas and receiver acceleration.
- **Wire format.** At 115200 baud, lines contain microseconds, ax, ay, az in g and gx, gy, gz in degrees per second. The board also sends #HID,profile,state. PAIR requests 60 seconds of advertising. ARM enables reports on a connected, secured, subscribed receiver. HOLD suppresses motion and releases buttons. STOP disarms. The ESP32 stops on disconnect, missing commands for 350 ms, sensor read errors or BOOT while running.
- **BLE reports.** R,x,y,b conveys signed relative increments from −127 to 127. A,x,y,b conveys absolute coordinates from 0 to 32767. Button values 0, 1 and 2 mean release, left and right. HID report 1 has a button byte followed by two signed bytes or two little-endian 16-bit values. The paper's 0–127 scaling alone does not define absolute positioning. The firmware uses separate reports at build time and releases a click after approximately 32 ms. Test support on each receiver using [HID over GATT](https://www.bluetooth.com/specifications/specs/hid-over-gatt-profile/) and the [Espressif HID reference](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/bluetooth/esp_hidd.html) as background.

## How to evaluate the prototype

1. Record display model, measured geometry, mounting, software settings, eye detector, device firmware, receiver, lighting and date. Obtain participant permission and use anonymous trial IDs.
2. With output off, perform the full calibration, a neutral check and at least three checks each at small left, right, up and down turns. Keep the seat fixed. Repeat neutral after five minutes to observe drift.
3. Separately test a measured lateral move, height change and distance change. Log whether the movement warning fired. Realign each time and compare estimates to an independent manual measurement. Repeat slow changes and mixed changes. Include failures, timeouts and repeat calibrations.
4. Each completed five-point test produces results/hardware/check-*.csv. The error_px column uses the tested seat, even if it failed. fixed_error_px uses the original seat and the same rotation-corrected samples. This comparison isolates the position update. Run tools/summarize.py against that directory to report median, worst and reduction. Positive reduction favours the tested seat. Preserve all trials. Synthetic trials go into results/demo.
5. On a benign surface count successful, missed and wrong-button clicks for each direction. Observe unwanted clicks during reading, blinking, talking and ordinary head turns. Record observation time. Test pause, unplug, link loss and reconnection before relying on it.
6. Compare relative and absolute routing per receiver and OS. Check axis direction, centre, corners, button release and reconnect. Measure true input-to-display latency externally if reporting it. A 30 fps camera alone has a 33.3 ms frame period. Detector time excludes capture, smoothing, transport and display latency.

**Verification boundary.** Software tests exercise synthetic gaze, sensor and failure cases, and a generated eye pattern. Both ESP32 profiles were compiled. A headless browser ran the default grid, the five-point checks and a simulated seat change. A separate screen test exercised the offline target board and operator confirmation. No physical glasses, BLE receiver, Pi or near-eye illumination were validated. The manuscripts' pixel errors, gesture accuracy and latency cannot be attributed to this revision.
