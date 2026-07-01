# Auto Brightness Camera Capture

This project contains a Python capture workflow for Daheng/Galaxy cameras using `gxipy`.

The current active script is:

```text
main.py
```

It is currently configured for **2-camera testing**:

- Master camera
- Slave1 camera

## Project Structure

The active entrypoint remains:

```text
main.py
```

The implementation is split into modules:

```text
config.py          Settings, master camera, and slave camera definitions
autobrightness.py  Master auto-brightness logic
blur_check.py      Focus/blur scoring
main.py            Camera initialization, capture flow, and image saving
```

## What The Script Does

`main.py` performs these steps:

1. Detects connected cameras.
2. Verifies that the configured master and slave1 serial numbers are available.
3. Creates output folders if they do not exist.
4. Opens the active cameras.
5. Sets both cameras to manual exposure and manual gain.
6. Runs auto-brightness calibration on the master camera.
7. Copies the final master exposure and gain to the slave camera.
8. Checks focus/sharpness for each active camera.
9. Captures a burst of frames from both cameras.
10. Saves images as JPG files.
11. Skips video creation by default.
12. Prints paired captured frame counts.
13. Safely stops and closes cameras even if an error occurs.

## Current Camera Configuration

The active camera configuration is controlled by `DEFAULT_CONFIG` in `config.py`.

Current serial numbers:

```python
MASTER_SN = "FDN25100117"
SLAVE1_SN = "FDN23120489"
```

Only `MASTER_SN` and `SLAVE1_SN` are required.

## Capture Settings

Current settings:

```python
TARGET_BRIGHTNESS = 120
TOLERANCE = 10
NUM_FRAMES = 30
FRAME_RATE = 30.0
INITIAL_EXPOSURE = 1000.0
INITIAL_GAIN = 1.0
MAX_EXPOSURE = 30000.0
MAX_GAIN = 24.0
BRIGHTNESS_ROI_SCALE = 0.6
FOCUS_LAPLACIAN_THRESHOLD = 20.0
FOCUS_TENENGRAD_THRESHOLD = 500.0
LIGHT_SOURCE_PRESET = 3
USE_HARDWARE_TRIGGER = True
MASTER_TRIGGER_OUTPUT_LINE = "LINE1"
MASTER_TRIGGER_OUTPUT_SOURCES = ("EXPOSUREACTIVE", "EXPOSURE_ACTIVE", "STROBE")
SLAVE_TRIGGER_INPUT_LINE = "LINE0"
SLAVE_TRIGGER_ACTIVATION = "RISINGEDGE"
```

Brightness calibration measures the converted RGB image's center region, not only bright raw highlights. The script is intentionally set to **30 FPS** and captures **30 paired frames** from the master and slave cameras.

## Outputs

The script creates these folders:

```text
Master_cam_images/
Slave_cam1_images/
```

Saved images use these names:

```text
Master_cam_images/MasterCam_img0001.jpg
Slave_cam1_images/Slave1Cam_img0001.jpg
```

AVI video creation is currently disabled.

## Focus Check

Focus is checked using a Laplacian sharpness score and a Sobel edge score.

If both scores are below:

```python
FOCUS_LAPLACIAN_THRESHOLD = 20.0
FOCUS_TENENGRAD_THRESHOLD = 500.0
```

the script prints a blur warning:

```text
NOTIFICATION: Image may be blurry. Adjust focus.
```

The script currently warns about blur but does not stop automatically.

## Running The Script

Install the required packages and Daheng/Galaxy camera SDK first.

Python dependencies used by the script:

```text
opencv-python
numpy
Pillow
gxipy
```

Run:

```powershell
python .\main.py
```

## Notes

- Existing image folders are not deleted automatically.
- New images may overwrite previous files with the same names.
- Camera cleanup is handled in a `finally` block.
- If a camera is missing, the script prints the missing serial number and exits.
