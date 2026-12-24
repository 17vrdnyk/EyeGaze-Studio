# Installation and calibration

**Setting up one Windows PC?** Follow the [illustrated project overview](https://17vrdnyk.github.io/EyeGaze-Studio/) and [first Windows session](Windows.md) for PowerShell commands, port checks, firmware upload, calibration and the first click.

[Overview](../README.md) · [Hardware checklist](Hardware.md) · [Research methods](Blueprint.md) · [Target board](../Target%20screen.html)

## Try it without the headset

1. Extract the complete folder to a writable location. On Windows use 64-bit Python 3.12 with the Python launcher and double-click **Open Dashboard.cmd**. First use needs internet access and runs Setup.cmd to install dependencies and run the tests. Press a key when the setup window asks. Allow a local browser window to open.
2. The app starts in **Simulation**. A generated eye moves with a simulated gaze ray. The selected built-in detector measures the rendered feature. When ONNX is selected the demo uses Orlosky. The simulator cannot move a mouse. Use Session log → Restore defaults and apply for the standard demo.
3. Click **Calibrate · 13 points**. Allow browser full screen. The demo follows the prompts automatically. Watch the five additional targets finish. The independent check reports pixel errors.
4. In **Live monitor** choose **Simulate a seat change**. Run **Realign seat**. Compare the estimated X, Y and distance with the generated position of 42 mm right, 18 mm up and 715 mm away using the default settings. These are idealised simulation values.
5. **End session** stops the local server. Closing the tab pauses output. Use End session or Ctrl+C in the terminal to release devices.

## Raspberry Pi 5 or Linux desktop

Use a 64-bit OS with Python 3.11 or 3.12, OpenCV, a browser, a free USB port for each device and permission to access the camera and serial port. From the extracted directory run the following. Use a local desktop session for calibration. These steps have not been exercised on a Pi.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m eyegaze
```

If the pinned OpenCV wheel is unavailable on the target architecture, use the distribution's OpenCV, NumPy and pyserial packages with Python 3.10+ and rerun the tests. Only standard OpenCV image functions are used. Windows pointer output is platform specific. The Pi sends movement and clicks to the ESP32 over serial.

## Build and connect

- Connect the C270 to the Pi or computer. Fit the inward camera and IMU rigidly. An unverified infrared emitter should remain disconnected. Electrical settings and subjective comfort do not establish eye safety. Refer to the [ICNIRP statement on LEDs](https://www.icnirp.org/cms/upload/publications/ICNIRPled2020.pdf).
- Use a classic ESP32 Dev Module with a compatible 3.3 V MPU6050 breakout, AD0 low, SDA GPIO21 and SCL GPIO22. Check your board's supply and I2C levels. Flash one of the profiles below, then connect USB serial to the processing unit. The configured rate is 115200. Close other serial monitors.
- Install PlatformIO Core on the build computer. Set the upload port explicitly for your own board. The examples use COM10. The firmware build uses platform espressif32 6.10.0 with its Arduino core 2.0.17. A generic ESP32 sketch or the earlier three-field acceleration-only sketch does not implement the return HID channel.

```powershell
pio run -d firmware -e esp32dev -t upload --upload-port COM10
```

For the absolute position variant change `esp32dev` to `esp32abs`. Re-pair after switching profiles, since hosts cache the mouse report descriptor. The relative firmware is also the default for an Arduino IDE build of firmware/EyeIMU/EyeIMU.ino with its adjacent MouseLink.h on ESP32 Arduino 2.0.17.

| Route | Firmware | Behaviour |
|---|---|---|
| Preview | Either | No pointer output. Start here. |
| Windows | Either | Direct mapping on the processing PC's primary display. Bluetooth pairing is unnecessary. |
| BLE relative | esp32dev | EyeGaze Mouse sends signed movement. Look toward a side to steer, return to the centre to stop. Tilt or no clicks. |
| BLE absolute | esp32abs | EyeGaze Point sends normalised positions with 15-bit X and Y. Requires a receiver that honours an absolute HID mouse and matches the calibrated display. |

The receiving device needs Bluetooth LE mouse support. Desktop and mobile receivers differ in pairing, pointer settings and absolute coordinates. Standard BLE mouse reports do not guarantee compatibility with every device. There is no USB HID gadget in this build. USB carries the sensor and return commands between the Pi and ESP32.

## Live session

1. Select the camera index in **Eye camera**. Start with Orlosky for a distinct pupil rim. Use Glint ring for dark captures with a visible, moving reflection pattern. Confirm the crosshair on all four corners.
2. In **IMU & gestures**, choose Refresh ports. Auto recognises one supported USB serial adapter. Check the selected device or enter the serial port such as COM10 or /dev/ttyUSB0. Map the sensor's axes into wearer-right, down and forward. Example `1,-3,2` applies to sensor X right, Y forward and Z up. This is mount specific.
3. In **Calibration** enter actual active display width and height, initial eye X/Y from display centre and perpendicular distance, all in mm. Default 530 × 298 at 650 mm is an example. Optional pivot offsets estimate displacement from head turns. Leave zero if unknown. Use the paired-screen procedure below only if the receiver has its own display.
4. Click **Apply settings** and **Connect devices**. Face straight ahead, keep still through 150 baseline samples and inspect the image and graphs. Refreshing camera, motion or fit settings restarts capture and requires calibration. Pointer-only tuning pauses output and keeps the mapping.
5. Use the exact 13 points, then five independent check points. The edge dots meet the boundary of the display by design. If a point stalls, improve focus, camera fit or detector consistency. An uninterrupted stable sample window is required. The calibration model stays in memory only.
6. A head turn is compensated immediately using the gyro estimate. After sliding or leaning, use **Realign seat**. Fixate three targets from the new position, then complete the five-point check. The app keeps the prior seat when a proposed correction fails. Smooth translation can escape the movement warning. A warning is a reason to recheck and is never an XYZ measurement.
7. Select the desired route and click method in **Pointer & HID**. For Bluetooth press **Advertise for 60 s**, then pair the matching mouse on your own receiver. The dashboard must report ready. Confirm the receiver is correct. Start with clicks off.
8. In Live monitor press **Arm output** after the check passes. Use a harmless test area. On Windows, F8 toggles and Esc pauses. On a Pi use **Pause output** or Ctrl+C in the terminal. The ESP32 BOOT button while running disables Bluetooth reports. Do not hold it during reset. A signal gap holds movement and a prolonged loss disarms it.
9. To use a different display or wearer, recalibrate. Save settings per device with **Session log → Save profile**. Keep validation files private and separate real data from demo results.

### A separate paired screen

Open **Target screen.html** on that device in a browser and show the numbered dots full screen. This self-contained page uses no network or tracking software. On the processing computer turn on **Use separate target page**, enter the displayed pixel dimensions and physical measurements and apply. Choose preview or a BLE route. A helper follows the prompt on the processing computer, calls out the number and presses Space once the wearer is fixating the correct dot. Numbers 1–13 train, 14–16 realign and 17–21 validate. This method needs coordination during setup. Close the target page after validation. Only the paired mouse is needed on the receiving device during ordinary use.

### Optional private archive review

The three built-in detectors and the simulator work without any external images or models. Archive review and model import require a matching private prototype ZIP. See the [test record](Validation.md) for measured detection coverage.

Median single-frame detector times on the test computer were approximately 4 ms for the revised ring detector and 204 ms for ONNX. These exclude camera, smoothing and receiver delays. At around 200 ms per frame, input may repeatedly trip the stale-signal checks. Use a faster detector or processor if that occurs. The optional model is best evaluated offline first.

After using the Studio, run the summary tool in its environment. Each row compares current and initial seat errors for the same five targets. A positive reduction means the current estimate had a smaller median error. Count aborted checks separately. Only completed checks generate CSV files.

```powershell
.\.venv\Scripts\python.exe tools/summarize.py results/hardware
.\.venv\Scripts\python.exe -m eyegaze review "path\to\eyeprototype3.zip" --detector ring --output review/ring
```

The image review writes a private contact sheet. For the optional original iris model use the following commands in the project root. The verified export is for iris boxes. The paper's pupil network weights were not supplied. Runtime performance must be checked on your actual processor.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-iris.txt
.\.venv\Scripts\python.exe tools/import_iris.py "path\to\eyeprototype3.zip"
```

The original ONNX metadata lists an Ultralytics AGPL-3.0 model. The model stays in your original ZIP until you import it. The simulator generates its own frames. Review rights and participant consent before redistributing eye imagery.
