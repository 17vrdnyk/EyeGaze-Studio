# Glasses build and hardware corrections

Start with the existing inward camera, MPU6050 and ESP32. Check the image before ordering lenses, lights or another sensor. No second camera or external markers are needed for the guided approach.

## 1 · Fix the frame first

| Priority | What to inspect or change | Pass condition in Preview |
|---|---|---|
| First | Make the camera mount adjustable for lens-to-eye distance, yaw and pitch. After fitting, lock the adjustment without stressing the PCB. Secure the lens focus. | The tracked feature stays sharp at centre and in all four corners. A blink hides it briefly and it returns to the same feature. |
| First | Keep the IMU on a rigid part of the same frame. Avoid hinges, flexible arms or a dangling breadboard. Mark the positive axes on the mount. | Turning, nodding and rolling move the corresponding dashboard trace. The angle returns near neutral after each turn. |
| First | Stabilise nose pads and temple contact. Add strain relief near the camera and IMU. Keep a slack loop behind the ear. | Ordinary cable movement or a slight nod does not shift the camera image relative to the eye. |
| Before printing | Provide clearance for eyelashes, prescription lenses and the field of view. Round edges, cover exposed contacts and keep hot electronics and the heavy processor away from the face. | The frame can be removed quickly. The stop button is accessible. Nothing presses against the eye or obstructs blinking. |
| Before repeating trials | Add witness marks for focus, angle and slide position. Record which eye is tracked. | Another fitting can reproduce the same frame position and focus. Recalibrate each time it is refitted. |

## 2 · Match the detector to the camera

1. With output paused, look at the uncalibrated Eye camera panel. A camera-only preview can run while the IMU is disconnected.
2. If the pupil is distinctly darker than the iris, start with **Orlosky · JEOresearch**. Exclude dark lens borders by adjusting the search inset from 36 px. Verify the ellipse stays on the pupil for left, right, up and down fixations.
3. A bright reflection on an otherwise dark image can look like a high-quality feature. For a visible group of five or six small, distinct reflections try **Glint ring**. Its centre must move repeatably on both axes. If it barely moves, correct the optics. Lowering the score cutoff cannot make a fixed reflection measure gaze.
4. For a very dark or cropped eye, check focus, the lens opening, exposure control and glare before using software gain. Software cannot restore saturated highlights or a pupil outside the frame.
5. Keep unverified infrared emitters disconnected. An image, supply voltage or comfort test cannot establish safe exposure. Use ambient light for bench work or a professionally assessed near-eye illumination system. Review the actual emitter, wavelength, optics, distance, current, exposure time and failure modes with a qualified supervisor. See [ICNIRP LED safety guidance](https://www.icnirp.org/cms/upload/publications/ICNIRPled2020.pdf).

## 3 · Wire with power disconnected

The firmware targets a **classic ESP32 Dev Module**. Confirm the markings and voltage requirements of your actual breakout before wiring. Different boards have different regulators and pull-ups.

| From | To | Verify |
|---|---|---|
| MPU6050 GND | ESP32 GND | Common reference |
| MPU6050 supply | Supply specified by that breakout | Confirm 3.3 V logic on SDA and SCL. Do not pull either signal up to 5 V. |
| MPU6050 SDA | ESP32 GPIO21 | Short, secured I²C run |
| MPU6050 SCL | ESP32 GPIO22 | Check the pin labels for the board you have |
| MPU6050 AD0 | Low | Address 0x68. The current firmware expects this address. |
| Camera USB | Pi or computer | Video device, separate from the ESP32 serial port |
| ESP32 USB | Pi or computer | Data cable, 115200 baud. Close other serial monitors before starting Studio. |

A plain USB power cable cannot carry the sensor stream. If the board resets when the camera starts, test the devices separately, check the supply under load and try direct ports or a suitable powered hub. Repeated read errors call for inspecting connectors, pull-ups, ground and cable length. The firmware retries sensor setup and stops movement during failure. [Espressif I²C reference](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/i2c.html)

## 4 · Bench test before putting the glasses on

- [ ] Flash one firmware profile using the [setup guide](Setup.md). Keep the BOOT button accessible during operation. Avoid holding it down at reset.
- [ ] Set the serial port explicitly when several adapters are attached. Auto recognises common USB UARTs and cannot identify the hardware behind an adapter. Disconnect unrelated USB serial devices before using Auto.
- [ ] Leave the frame facing forward and stationary through 150 baseline samples. Verify approximately 100 samples/s, acceleration magnitude near 1 g at rest and a stable bias. A growing rejected-packet count calls for a cable or firmware check.
- [ ] Check axes one at a time. The app expects wearer-right, down, forward. Use **1,-3,2** only for a board whose X points right, Y points forward and Z points up. For another orientation, determine the correct signed permutation.
- [ ] Check the whole video frame at the wearing distance. Refocus after tightening the mount. Verify glare or shadows cannot take over the crosshair.
- [ ] Measure the illuminated screen width and height, perpendicular eye distance, and horizontal and vertical offsets of the tracked eye from screen centre in mm. Right and down are positive. Leave unmeasured neck offsets at zero.

## 5 · Validate with clicks disabled

1. Use **Preview only**. Train on all 13 points, then check five independent positions. Set a maximum error in pixels that makes sense for the intended controls. A coarse pass may still miss small targets.
2. Fixate one point while turning the head gently. A constant error after returning to neutral suggests fit or yaw drift. Reconnect facing straight ahead and repeat the fit. A transient error on fast turns can come from sensor timing. Only adjust camera delay after measuring or comparing repeated trials.
3. Move the chair a measured amount along one axis at a time. Run **Realign seat** and the following check. Repeat even if the movement guard stays quiet. Compare with a manual measurement. A changed fit requires the full grid.
4. Pair your own receiver. First test motion in a blank drawing area, then enable one click method. Check both sides, release, a blink, loss of tracking, stopping and reconnecting. Keep a normal mouse or a helper available.
5. For emergency stop, use **Esc** on Windows or **Pause output** in Studio. Press **BOOT** on the running ESP32 for Bluetooth output. It cannot stop the direct Windows route. End session releases the devices.

## Changing hardware only if required

- **Standalone use** still needs a Pi or computer for camera processing. The ESP32 in this build reads the sensor and sends BLE mouse input.
- **Wired USB mouse output** would require an appropriate USB device controller and different firmware. The USB connection here carries serial data.
- **Continuous absolute position** needs an independent positional reference. The inward camera and MPU6050 cannot distinguish every possible stationary seat location. The three-fixation procedure supplies the missing information without adding hardware.
- **More stable heading** may benefit from another reference, but a heading sensor alone cannot recover X, Y and distance.

No production CAD file, verified optical exposure measurement or hardware certification is included. Use the bench checks as acceptance criteria for the next frame revision.
