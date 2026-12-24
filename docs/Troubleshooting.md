# EyeGaze Studio 6 | Faults and fixes

## Stop first if control is unpredictable

- **Windows** — press Esc to pause. F8 is a toggle and can turn output back on.
- **Raspberry Pi** — use Pause output or press Ctrl+C in the Studio terminal.
- **Bluetooth** — press BOOT on the running ESP32 to stop reports. Keep it released during reset. BOOT cannot stop direct Windows output.
- Switch to **Preview only** with **Click method** set to **Off**. Keep a conventional mouse available. Change one setting at a time and use a blank test area.
- Keep unverified near-eye infrared emitters disconnected. Never raise emitter power to fix a dark image. Have the actual optical setup assessed before use. See [ICNIRP guidance on LED safety](https://www.icnirp.org/cms/upload/publications/ICNIRPled2020.pdf).

## Which reset do I need?

| What changed | What to do |
|---|---|
| Nothing moved, but accuracy looks worse | Run **Recheck** at five points. Inspect the individual errors. |
| Your chair, height or distance changed and the frame still fits the same | Pause. Select **Realign seat**. Follow three targets and then five check points. |
| The glasses slipped, the camera moved, a new person is wearing them or the display changed | Refit, update measurements and redo the **13-point calibration**. |
| Yaw drifts, the ESP32 restarted or the IMU was remounted | Reconnect facing straight ahead. Wait for 150 stationary samples and redo all 13 points. |

## 1. Startup and dashboard

| # | Symptom | Check or fix |
|---|---|---|
| 01 | Launcher closes or Python is missing | Extract the whole ZIP to a writable folder. Install 64-bit Python 3.12 with its launcher. Run Setup.cmd and read the first error. |
| 02 | Package installation fails | Check internet access and the Python version. Retry Setup.cmd. On a Pi, use the Linux instructions in README.md. |
| 03 | Terminal runs but the browser is blank | Open the exact local address printed by the current process on the same computer. The port can change on restart. |
| 04 | Camera shows a drawn eye | This is Simulation. A generated camera pattern drives the detector. Select Connect devices for live tracking. |
| 05 | Settings appear to have no effect | Apply settings. Finish or cancel an active target sequence first. Check the Session log for rejected values. |
| 06 | Calibration disappears after a restart or profile load | Profiles save settings only. A new session or a change to capture, motion or geometry can require a fresh calibration. |
| 07 | Devices stay busy after closing the tab | Press Ctrl+C in the old terminal or use End session before opening another instance. Closing the tab can leave the server running. |
| 08 | Local server unavailable or output pauses in another app | Check the terminal, return to the dashboard and keep it running. Studio pauses if it loses dashboard updates for more than 2.5 seconds. |

## 2. Camera, mounting and detection

| # | Symptom | Check or fix |
|---|---|---|
| 09 | Wrong camera or no video | Check camera permissions, close other camera apps and try the correct camera index. Reconnect after each change. |
| 10 | Camera stalled or frozen | Pause, reconnect the camera directly to another USB port and check the data cable. Restart Studio if the driver remains busy. |
| 11 | Eye is blurred | Clean the lens and adjust focus at the actual wearing distance. Secure the lens and frame before calibration. |
| 12 | Pupil disappears at screen edges | Reposition the camera until the tracked feature stays in view at all four corners. Check for eyelid obstruction. |
| 13 | Dark video or low contrast | Check lens obstruction and room lighting. Adjust brightness, contrast or low-light boost in small steps. Check that the pupil boundary remains visible. |
| 14 | Bright white patches or joined reflections | Reduce glare and image gain. For Glint ring, tune Ring threshold from the default 120 while watching the crosshair. |
| 15 | Pupil ellipse finds nothing | For dark footage like the original ZIP, try Glint ring if the compact reflections are visible. For a distinct pupil rim try the default Orlosky detector or Pupil ellipse. Recalibrate after switching. |
| 16 | Glint ring loses the eye | It expects five or six distinct reflections around a dark region. If the pattern is hidden, change the camera angle or use another reliable detector. |
| 17 | Crosshair follows a lash, eyelid or glare | Correct camera framing and lighting. Raise the minimum score gradually from 0.58 if false matches persist. Check all corners again. |
| 18 | Score is high but gaze barely moves | Keep the head still and look left, right, up and down. A stationary reflection can score highly. Choose a feature that moves repeatably on both axes. |
| 19 | Loss during blinks | A brief hold is expected. Look steadily at the screen again. Re-arm only after the signal returns. Never force predictions through a closed eye. |
| 20 | Failure only with prescription lenses or changing light | Check for a second reflection or a shifting frame. Adjust camera angle and ambient lighting, then recalibrate under the conditions of use. |
| 21 | ONNX model missing or wrong shape | Install the optional iris dependencies and import the original best.onnx using the README instructions. The archive model locates the iris. |
| 22 | ONNX live view is too slow | Check detector time and frame rate. Use a faster detector with verified tracking. Frame gaps above 200 ms repeatedly interrupt pointer readiness. |

**Observed on your archive.** Of 66 photos, Glint ring accepted 32, Iris ONNX accepted 38 and Pupil ellipse accepted zero. Some images show closed or obscured eyes. Orlosky also accepted zero on this dark set. On the test PC the median detector times were about 4 ms for the ring and 204 ms for ONNX. The photos lack gaze labels, so these figures measure coverage and processing time only.

## 3. ESP32, serial and MPU6050

| # | Symptom | Check or fix |
|---|---|---|
| 23 | ESP32 port missing | Use a USB data cable. Check the actual port in Device Manager or the Pi device list. COM10 is an example. |
| 24 | Serial access denied | Close the Arduino serial monitor, PlatformIO monitor and duplicate Studio instances. On Linux check permission for the selected serial device. |
| 25 | Firmware upload fails | Disconnect Studio first. Verify the selected board and upload port. Use the supplied PlatformIO project for a classic ESP32 Dev Module. |
| 26 | MPU6050 missing | Power down before rewiring. Check common ground, SDA on GPIO21, SCL on GPIO22 and AD0 low for address 0x68. Verify the module supply and I²C logic levels against its board documentation. |
| 27 | MPU6050 read errors or random resets | Inspect loose connectors, power stability and cable strain. Test with the headset stationary. Reconnect and recalibrate after a reset. |
| 28 | Waiting for seven-field IMU packets | Use the supplied firmware at 115200 baud. It must send a timestamp, three accelerations and three angular rates. The old acceleration-only sketch cannot provide orientation. |
| 29 | Baseline stalls below 150 | Keep the frame still, face forward and remove vibration or cable pull. At 100 Hz, 150 clean samples take about 1.5 seconds. |
| 30 | Turning registers as nodding or rolling | Correct the signed sensor axes in IMU & gestures. The order is wearer-right, down, forward. Use 1,-3,2 only when sensor X points right, Y forward and Z up. |
| 31 | Axis settings rejected | Enter each axis number once, separated by commas with no spaces. The three signed directions must form a right-handed coordinate system. |
| 32 | IMU timing gap or repeated reset | Check for USB interruptions, competing applications and processor overload. Use a direct USB connection. Restart the baseline after fixing the cause. |
| 33 | Yaw slowly changes while still | Reconnect while facing forward and repeat the baseline and calibration. The MPU6050 has no absolute heading reference. Periodically recheck during long sessions. |

## 4. Calibration and positioning

| # | Symptom | Check or fix |
|---|---|---|
| 34 | Calibration button disabled | Wait for both a valid eye feature and a synchronized IMU. Pause output and apply any pending settings. |
| 35 | Full screen fails or calibration closes | Allow full screen. Keep the target tab visible. Switching tabs or exiting full screen cancels the sequence. |
| 36 | Targets look clipped at the edges | The grid uses the exact screen boundaries. Look at the centre of the visible arc at the edge. Keep the browser at 100% zoom. |
| 37 | No moving dot, or the first target waits forever | Check Use separate target page. Turn it off for the local display. For another device, the helper must press Space on the processing computer at every fixation. |
| 38 | Target progress keeps returning to zero | The default fit waits one second and requires 50 consecutive valid samples. A blink, missing IMU reading or sample gap over 240 ms clears the window. Stabilize the signal before reducing sample count. |
| 39 | Progress fills but the dot never advances | The recent samples vary too much. Hold one fixation, steady the frame and check for a jumping feature. A confirmed target times out after 30 seconds. |
| 40 | Too little eye travel or missing one axis | Confirm that the feature moves horizontally and vertically. Avoid following the dots mainly by turning the head. Repeat all 13 points. |
| 41 | Inconsistent samples or five-point check failed | Check that the wearer watched each requested target. Inspect the worst point and repeat after correcting fit, screen measurements or glare. Keep output disabled. |
| 42 | Almost constant offset across the screen | Check eye X and Y from the display centre in mm. Right and down are positive. If the frame slipped, refit and repeat calibration. |
| 43 | Centre accurate but edges wrong | Verify lit width and height without the bezel, perpendicular eye distance and full-screen pixel dimensions. Check corner visibility. Leave unmeasured neck pivot offsets at zero. |
| 44 | Gaze moves the wrong way on head turns | Test a fixed dot with small turns, nods and tilts separately. Check IMU axes and neutral pose first. If eye-only movement is reversed, check image mirroring and target order, then recalibrate. |
| 45 | Short jumps during fast turns | Compare slow and quick turns at one target. Camera and gyro timing can differ. Reduce processing load, use the faster detector and check the mount. Persistent timing errors may require latency compensation in the software. |
| 46 | Seat moved with no warning | A slow slide can escape the acceleration trigger. Run Realign seat manually after changing height, distance or lateral position. |
| 47 | Frequent false seat warnings | Check for vibration and cable tugging. Confirm the baseline. If needed, raise Movement warning slightly from 0.09 g and repeat controlled shifts. Higher settings can miss real movement. |
| 48 | Insufficient angle between targets | Hold the new seat position throughout all three fixations. Confirm the three directions differ and the detector follows them. For a separate display use points 14–16. |
| 49 | Realignment inconsistent or implausible distance | Verify mm versus pixels, screen dimensions, eye distance and the selected targets. Repeat once while still. If the move was large, remeasure and start all 13 points again. |
| 50 | Previous seat still shown after alignment | The candidate is committed only if all five validation targets produce a passing check. A failed proposal leaves the prior seat active and output locked. |
| 51 | Check passes but small buttons are missed | At 1920 × 1080 the limits allow about 88 px median and 176 px worst error. Set a tighter Maximum target error, test real button sizes in Preview, use larger controls and improve calibration before enabling clicks. |

**Physical limit.** The wearer can be stationary at two different positions with identical eye direction and IMU readings. The movement warning cannot measure that displacement. Treat the three-target result as a model estimate. Continuous absolute position would need an independent reference. See [Woodman’s inertial navigation report](https://www.cl.cam.ac.uk/techreports/UCAM-CL-TR-696.html).

## 5. Pointer, tilt and dwell

| # | Symptom | Check or fix |
|---|---|---|
| 52 | Arm output is unavailable | Use live hardware, a passing check and a route other than Preview. Look steadily inside the screen for at least 0.4 seconds. Bluetooth also requires the matching profile to show ready. |
| 53 | Cursor freezes, especially at edges | Watch for invalid or off-screen gaze. Move back toward centre. A loss longer than about half a second can disarm output. Recheck the fit if it repeats. |
| 54 | Cursor jitters while fixating | Fix feature jumps and frame movement first. If noise remains, try increasing Moving average from 5 to 7 frames. More averaging increases lag. |
| 55 | Cursor feels delayed | Compare detector time, input rate and the pointer response. If tracking is stable, try reducing Moving average from 5 to 3. Retest jitter. |
| 56 | Pointer flies across the screen | Pause immediately. In relative mode reduce speed from the 650 counts/s default. In absolute mode recheck display geometry and the receiver mode. |
| 57 | Tilt does nothing | Select Head tilt. Check the roll graph. Start upright, pass the default 12° threshold and return within 4° of neutral in 1.8 seconds. Keep gaze near the initial target. The motion filter must also accept the movement. |
| 58 | Wrong mouse button fires | Negative roll requests left click and positive roll requests right click. Check the roll sign using the graph. Correct the mount or axis mapping. If the axes are correct, use Swap tilt buttons for your preferred layout. |
| 59 | Normal head movement causes clicks | Disable clicks first. Check baseline and mounting. Raise Tilt angle gradually, or increase cooldown above 400 ms for repeated triggers. Recheck ordinary reading and talking. |
| 60 | Dwell fires while reading | Increase Dwell time from 1.25 s or reduce Dwell radius from 32 px. Keep clicks off during ordinary viewing if accidental activations persist. |
| 61 | Dwell never fires or cannot click twice | Hold within the radius for the full dwell time. After one click, look more than 2.2 radii away, about 71 px by default, then return. Dwell is unavailable in BLE relative mode. |
| 62 | Pointer stops after changing settings | Applying settings pauses output by design. Check the Session log, recalibrate if required and arm deliberately. |

## 6. Bluetooth and other devices

| # | Symptom | Check or fix |
|---|---|---|
| 63 | Mouse absent from Bluetooth list | Connect the ESP32 to Studio, pause output and select Advertise for 60 s. Check that another receiver has not already connected. |
| 64 | Paired but not ready | Confirm the intended receiver is connected and supports BLE mouse input. Disconnect and pair again. Wait for ready before arming. |
| 65 | Firmware profile mismatch | Match BLE relative to esp32dev / EyeGaze Mouse. Match BLE absolute to esp32abs / EyeGaze Point. Forget and re-pair after changing firmware. |
| 66 | Pointer steers instead of landing on the target | Relative mode controls speed and direction. Look near centre to stop. For direct coordinates use Windows on the primary PC display or BLE absolute on a compatible receiver. |
| 67 | Relative pointer creeps at rest | Check centre calibration first. Increase Relative centre dead zone slightly from 0.18 if needed. A larger dead zone reduces response near centre. |
| 68 | Absolute coordinates ignored or distorted | Check receiver support and correct display size. If absolute mouse input is unsupported, switch firmware and route to relative, then re-pair. |
| 69 | Separate display has the wrong scale | Open Target screen.html full screen on the receiver. Copy its displayed pixel dimensions and measure its lit area. Use 1–13 for training, 14–16 for realignment and 17–21 for checking. Recalibrate after rotation or resizing. |
| 70 | BLE disconnects or stops moving | Check power, distance, USB and processing delays. A 350 ms gap in commands disarms the firmware. Restore the link, check ready and arm again. |
| 71 | USB cable gives no mouse on another computer | This version uses USB for serial data. Keep the processing PC or Pi connected. Use BLE for the other host. Native USB mouse operation requires a separate implementation. |
| 72 | Windows output goes to the wrong monitor | Direct Windows mode uses the primary display. Make the intended monitor primary, reopen Studio there and repeat calibration. |

## 7. Testing and project records

- **No CSV appears** — complete all five check points. Aborted checks have no CSV. Check write access to the extracted project folder.
- **Results look unusually good** — separate results/demo from results/hardware. Simulation tests the calculations using generated inputs.
- **Unsure whether seat correction helped** — compare error_px with fixed_error_px for the same five targets. A smaller median after correction indicates improvement in that trial. Record rejected or aborted trials separately.
- **Unable to reproduce a failure** — note the Session log message, camera score, input rate, IMU state, display measurements, route and action just before the fault. Save a settings profile. Repeat one change at a time.
- **Before a demonstration** — verify centre and corners, a small turn, a seat shift, one blink, both click directions and the stop control on a harmless test surface. Keep clicks off until pointing is reliable.

These are troubleshooting notes for the current software. The archive counts are observations. The other entries describe possible faults and expected safeguards. Physical headset accuracy, Pi performance and receiver compatibility still require hardware testing.
