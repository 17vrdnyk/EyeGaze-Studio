# Contributing to EyeGaze Studio

## Project roles

| Area | Contribution |
|---|---|
| Mechanical design | 3D glasses model, adjustable lens carrier, IMU seat, fit and cable routing |
| Embedded electronics | MPU6050 acquisition, serial transport and Bluetooth HID |
| Computer vision | Eye feature detection, gaze calibration and position correction |
| Interaction and validation | Accessible controls, dashboard, test protocol and error analysis |

Contributor names and links can be added with each member’s permission. For a frame contribution include a revision number, units, source CAD format, printable export, tolerances and a short description of the fit checks. Remove author metadata or identifiers that are not intended for publication. No production frame files are included in this edition.

## Before proposing a change

1. Start in Simulation and keep hardware output disabled while developing.
2. Use Python 3.12. Install requirements.txt and run `python -m unittest discover -s tests -v`. Run `node --check web/app.js` for JavaScript changes.
3. Build firmware changes with `pio run -d firmware -e esp32dev -e esp32abs`. Record the board and toolchain. Report separately whether a real device was tested.
4. Describe observed behaviour, expected behaviour and how to reproduce the difference. Use a generated pattern or a consent-cleared test case. Never attach personal eye images, profiles, serial identifiers, full logs, credentials or private papers.
5. Explain the effect on lost tracking, emergency pause and click release. Changes to calibration should report independent target errors before and after.

The upstream EyeTracker notice applies to the adaptation described in the [references](docs/References.md). A project-wide redistribution license has not been selected by the team.
