# Implementation references

The numbering follows the development notes. These projects were reviewed at source level. The firmware builds with the Arduino ESP32 BLE classes included in the pinned PlatformIO platform. It does not require three additional BLE libraries.

| Reference | Inspected implementation | How Studio uses the idea |
|---|---|---|
| [7] [T-vK / ESP32-BLE-Mouse](https://github.com/T-vK/ESP32-BLE-Mouse) | BleMouse.cpp and BleConnectionStatus.cpp | Relative X/Y reports, separate press and release, and connection state. Studio uses two buttons and a short release timer. |
| [8] [n1rml / esp32_airmouse](https://github.com/n1rml/esp32_airmouse) | main/main.cpp | Separate motion and HID work, handling missing sensor data. Studio sends raw samples to the processor and estimates orientation there. It has no DMP dependency. |
| [9] [JEOresearch / EyeTracker](https://github.com/JEOresearch/EyeTracker) | OrloskyPupilDetector.py and OrloskyPupilDetectorLite.py | The full detector supplied the dark-region and multi-threshold approach. The local implementation adds a vectorised search, a bounded crop, rim contrast, contour refinement and a confidence result. [MIT license](JEOresearch-LICENSE.txt). |
| [10] [alexz006 / ESP32-BLE-Combo](https://github.com/alexz006/ESP32-BLE-Combo) | BleCombo.cpp | Report separation and notification state on connection changes. Studio exposes only mouse input. |

## Other reading

- [Bluetooth SIG, HID over GATT](https://www.bluetooth.com/specifications/specs/hid-over-gatt-profile/) describes the Bluetooth profile. Receivers can differ in how they handle absolute reports.
- [Espressif Arduino I²C](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/i2c.html) covers bus configuration.
- [Woodman, An introduction to inertial navigation](https://www.cl.cam.ac.uk/techreports/UCAM-CL-TR-696.html) explains why inertial position estimates drift.
- [ICNIRP statement on LEDs](https://www.icnirp.org/cms/upload/publications/ICNIRPled2020.pdf) gives optical safety background.

The full research papers, raw eye images, third-party test clip and trained iris model are excluded. Refer to the [method](Blueprint.md) for the original design and engineering changes.
