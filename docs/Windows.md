# From ESP32 to your first gaze-controlled pointer

[Project overview](../README.md) · [Hardware checklist](Hardware.md) · [Troubleshooting](Troubleshooting.md) · [Pi and paired screens](Setup.md)

**First experiment** — one Windows PC, its primary monitor, one inward USB camera, a classic ESP32 Dev Module and an MPU6050. The PC processes the images and moves the Windows pointer. The board reports motion over USB. You can leave Bluetooth off and skip the Pi for this test.

> Keep the mouse or keyboard within reach. **Esc pauses output** on Windows. F8 toggles output and can turn it on again. Test on a blank surface with clicks disabled. Flashing replaces the program currently on the selected ESP32. Keep a copy of any sketch you want to restore.

## 1. Identify the board and connect the sensor

Inspect the module label before applying power. This build targets a **classic ESP32** such as an ESP32-WROOM-32 on a compatible development board. Stop if yours is a C3, S2, S3, ESP32-CAM or a different design. Check its actual pinout and Bluetooth capabilities before choosing firmware. A prewired sensor can stay in place if it matches this map.

Disconnect USB and other power before changing connections.

| MPU6050 breakout | Classic ESP32 Dev Module |
|---|---|
| GND | GND |
| VCC or VIN | 3V3 only if the breakout supports 3.3 V input. Confirm its supply and that I²C pull-ups are 3.3 V. |
| SDA | GPIO21 |
| SCL | GPIO22 |
| AD0 | Low for address 0x68. Use the board’s low strap or GND as documented. |
| INT | Unused by this polling firmware |

Connect the ESP32 to the computer with a **USB data cable**. Plug the inward camera into its own USB port on the PC. Secure the IMU to the same rigid frame as the camera. Leave any unverified near-eye infrared emitter disconnected. See [optical safety and fitting](Hardware.md) and [Espressif’s I²C reference](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/i2c.html).

**Checkpoint** — no exposed contacts near the face, no loose power wires, and the camera and ESP32 have independent USB connections to the processor.

## 2. Prepare Windows

1. [Download the ZIP](https://github.com/17vrdnyk/EyeGaze-Studio/archive/refs/heads/main.zip) and extract all files into a writable folder. Open the folder containing **Setup.cmd**, **Open Dashboard.cmd** and **firmware**.
2. Open PowerShell in that folder. All commands below run from this folder. Check `python --version`. Use 64-bit [Python 3.12](https://www.python.org/downloads/windows/). The launcher uses `python` if it is 3.12 and otherwise tries `py -3.12`.
3. Run the following commands one at a time. Setup creates a project-local environment. Press a key when Setup prompts you. No environment activation is required.

```powershell
.\Setup.cmd
.\.venv\Scripts\python.exe -m pip install platformio==6.2.0
.\.venv\Scripts\pio.exe --version
```

**Checkpoint** — the test suite finishes with **OK** and the final command prints the PlatformIO version. Internet access is needed for the first package installation and the first firmware build. A failed test or package error should be resolved before proceeding.

## 3. Find the USB port and build the firmware

With the ESP32 **unplugged** run the first command below. Reconnect the board and run that same command again. The new USB serial entry is the candidate. Confirm that it disappears when you unplug the board. Windows Device Manager → Ports (COM & LPT) can show the same change.

```powershell
.\.venv\Scripts\pio.exe device list
```

Look for an ESP32 USB bridge such as CP210x or CH340. Ignore entries labelled **Standard Serial over Bluetooth link**. No new port means you should check the cable, USB socket and correct bridge driver. Do not guess by port number. Use the board manufacturer's driver instructions.

Build the default profile without changing your board.

```powershell
.\.venv\Scripts\pio.exe run -d firmware -e esp32dev
```

**Checkpoint** — the build reports **SUCCESS**. This is the same firmware profile used by the direct Windows route and the optional relative Bluetooth mouse.

## 4. Flash once and check raw readings

End any running Studio session and close any serial monitor using this port. Set the port in the same PowerShell window. Enter only the name you verified, such as COM7 if that is what appeared.

```powershell
$port = (Read-Host "Verified ESP32 USB port").Trim().ToUpperInvariant()
if ($port -match '^COM[1-9][0-9]{0,3}$') {
    .\.venv\Scripts\pio.exe run -d firmware -e esp32dev -t upload --upload-port $port
} else { throw "Invalid COM name" }
```

If the uploader stays at **Connecting**, hold **BOOT**, briefly tap **EN/RESET** while still holding BOOT, then release BOOT when writing begins. After upload, tap **EN** once with BOOT released if the sketch does not start. [ESP32 boot mode selection](https://docs.espressif.com/projects/esptool/en/latest/esp32/advanced-topics/boot-mode-selection.html)

Check the stream at **115200 baud**.

```powershell
.\.venv\Scripts\pio.exe device monitor --port $port --baud 115200
```

Expect a changing timestamp in microseconds, three acceleration values in g and three angular rates in degrees per second. A sample stream might look like this.

```text
1250000,0.00300,-0.99900,0.01200,0.2400,-0.1100,0.0400
#HID,relative,offline
```

- At rest the acceleration magnitude should be near 1 g. Which component dominates depends on mounting. Rotate the frame gently and check that the last three values change.
- `#HID,relative,offline` is normal when you are using direct Windows output. `# MPU6050 missing` means to power down and inspect the sensor wiring, address and supply. An older three-number sketch cannot provide the needed gyro data.
- **Press Ctrl+C and wait for the PowerShell prompt** before launching Studio. Leaving the monitor open blocks Studio from using that port.

## 5. Check the software before wearing the frame

Double-click **Open Dashboard.cmd**. Leave the terminal running. If the browser does not open, use the local address printed in this terminal. The public GitHub page is a guide. The local dashboard is the one that can use hardware.

In Simulation, choose **Calibrate · 13 points**, allow full screen and wait for the five check targets. Select **Simulate a seat change** and then **Realign seat**. This confirms the control flow. Simulation cannot move your pointer and its calibration is separate from live calibration.

## 6. Fit the glasses, measure and connect

Measure the width and height of the lit display area with a ruler. Enter both in millimetres in Calibration.

| Panel | First settings |
|---|---|
| Eye camera | Select the inward camera index. Begin with **Orlosky · JEOresearch** for a dark pupil with a clear rim. Select **Glint ring** only for five or six distinct reflections on a dark field that move reproducibly with your gaze. |
| IMU & gestures | Enter the verified USB port. Use signed axes for wearer-right, down and forward. If board X points right, Y forward and Z up, the correct mapping is `1,-3,2`. Check your actual mounting. |
| Calibration | Enter lit width, lit height, perpendicular eye-to-screen distance and the tracked eye's X/Y offset from screen centre. Right and down are positive. An eye 20 mm above centre has Y = −20. Leave neck offsets zero unless measured. Turn **Use separate target page** off. |
| Pointer & HID | Select **Preview only** and **Off** for clicks. |

Apply settings. Face the screen squarely with the camera and IMU rigidly mounted. Select **Connect devices**. Stay still until the baseline reaches **150 / 150**. This takes about 1.5 seconds of clean samples at 100 Hz. If you started in the wrong pose, choose **Reconnect and zero** while paused. This clears the calibration.

**Three checks before training**

- The image must show the tracked eye. Close other camera apps if needed. Check focus across all four corners. The crosshair must follow the same feature, including after a blink. A high score on an eyelid or fixed reflection is a failed check.
- In IMU & gestures, check for a rate near 100 Hz and stable readings. A camera-only preview is possible without a working IMU. The arm function stays blocked.
- Turn, nod and tilt separately. Yaw, pitch and roll should respond respectively and return close to neutral. Correct the axis mapping before training. Recheck after adjusting the frame.

## 7. Train and validate

Use the primary display, 100% browser zoom and full screen. Sit in the posture you measured. Choose **Calibrate · 13 points**. Follow the centre of each target with your eyes in the displayed order. Edge dots touch the boundary intentionally. Hold the chair still and allow normal blinks.

| Stage | What to expect |
|---|---|
| Training | 13 locations in rows of 3, 2, 3, 2, 3. Each waits one second, then needs a stable window of 50 readings by default. A blink can restart a window. |
| Check | Five different points follow automatically. Review the median, worst and each individual error in Calibration. |
| Pass | Median at most 4% and worst at most 8% of the pixel diagonal, subject to any stricter pixel cap. At 1920 × 1080 this is about 88 px and 176 px. A pass can still miss small controls. |
| Failure | Keep output paused. Check focus, wrong feature, seat movement, millimetres, axis signs and timing. Repeat the fit after correcting the cause. |

Use **Maximum target error** to tighten the worst-point limit for a particular task. If you change calibration settings, expect to repeat training. Test at the intended button size in Preview before enabling clicks.

## 8. Move the Windows pointer and test clicks

1. With the check passed, open **Pointer & HID**, set **Pointer output → Windows**, keep **Click method → Off**, and apply. Plug both devices into this PC. No Bluetooth pairing is needed.
2. Open a blank drawing area or empty editor window on the primary monitor. Keep the dashboard running. Look steadily inside the display for at least 0.4 seconds. In Live monitor choose **Arm output**, or press **F8** on Windows. Look from centre to large targets at each corner.
3. Press **Esc**. Verify that eye motion no longer moves the pointer. Arm again, cover the camera briefly, and verify that movement holds. A prolonged loss should disarm it. Recover a valid signal before arming again.
4. Pause, choose **Dwell** and apply. Arm, then look at a harmless large target for the default 1.25 seconds inside a 32 px radius. Expect one left click. Look more than about 71 px away before trying again. Disable it if ordinary reading causes clicks.
5. Alternatively, choose **Head tilt**. Start upright, keep looking at the same target, tilt past the default 12° and return within 4° of neutral within 1.8 seconds. The acceleration and timing checks also have to pass. Negative roll requests left click and positive requests right. Verify the graph first. Use **Swap tilt buttons** if preferred. Avoid uncomfortable motion.
6. Test Esc again. Select **End session** to release both USB devices. Use Ctrl+C in the Studio terminal if the dashboard is unavailable.

## 9. Test correction and record what happens

Return to Preview. Fixate one point, slowly turn a few degrees each way and run **Recheck**. After moving the chair, use **Realign seat** at three known targets and complete the new five-point check. Deliberately test a slow shift that the movement warning might miss. Repeat the whole fit if the camera or glasses moved on your face.

Compare the two estimates in **Calibration**. Use **Session log → Save profile** for settings. A saved profile does not store the learned eye model. Completed checks are separated in `results/hardware` and `results/demo`. Run the summary tool after completing a hardware check.

```powershell
.\.venv\Scripts\python.exe tools\summarize.py results/hardware
```

A positive median improvement compares the tested seat with the original seat on the same five fixations. Keep private trial files local. The [validation record](Validation.md) includes a trial sheet.

## 10. Optional Bluetooth test after Windows works

Pause output. With the default build select **BLE relative**, turn clicks off, apply, and choose **Advertise for 60 s**. Pair **EyeGaze Mouse** on your intended receiver. When the dashboard says ready, arm. Looking towards an edge steers the pointer. Return to centre to stop. Dwell is unavailable in relative mode.

For absolute Bluetooth pointing on a supporting receiver, use the **esp32abs** profile in the flash command instead. Forget the old pairing and pair **EyeGaze Point**. Use **BLE absolute**. For a different screen, enter that screen's measurements and follow the [paired-display procedure](Setup.md#a-separate-paired-screen). There is no wired USB HID mode in this build.

**Stop controls** — Esc on the Windows processing computer, Pause output on the dashboard, or BOOT on the running ESP32 for BLE reports. BOOT alone cannot stop direct Windows pointer injection.

[PlatformIO upload options](https://docs.platformio.org/en/latest/core/userguide/cmd_run.html) · [Port discovery](https://docs.platformio.org/en/latest/core/userguide/device/cmd_list.html) · [Faults and fixes](Troubleshooting.md)
