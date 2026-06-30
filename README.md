# Auto Brightness Camera Capture

This project contains Python scripts for capturing images from Daheng/Galaxy cameras using `gxipy`.

The current active script is:

```text
3cam_autoBrightness.py
```

Despite the filename, it is currently configured for **2-camera testing**:

- Master camera
- Slave1 camera

Slave2 is temporarily disabled in the active camera list.

## What The Script Does

`3cam_autoBrightness.py` performs these steps:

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
11. Creates AVI videos.
12. Prints delivered/lost frame counts.
13. Safely stops and closes cameras even if an error occurs.

## Current Camera Configuration

The active camera configuration is controlled by `CAMERA_CONFIGS` in `3cam_autoBrightness.py`.

Current serial numbers:

```python
MASTER_SN = "FDN25100117"
SLAVE1_SN = "FDN25071778"
SLAVE2_SN = "FDN25050863"
```

Only `MASTER_SN` and `SLAVE1_SN` are active right now.

## Capture Settings

Current settings:

```python
TARGET_BRIGHTNESS = 120
TOLERANCE = 10
NUM_FRAMES = 720
FRAME_RATE = 30.0
INITIAL_EXPOSURE = 1000.0
INITIAL_GAIN = 1.0
MAX_EXPOSURE = 30000.0
MAX_GAIN = 24.0
FOCUS_THRESHOLD = 80.0
```

The script is intentionally set to **30 FPS** because the goal is image quality, auto brightness, and focus checking rather than maximum frame rate.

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

The script also creates:

```text
Master_Cam.avi
Slave1_Cam.avi
```

## Focus Check

Focus is checked using a Laplacian sharpness score.

If the score is below:

```python
FOCUS_THRESHOLD = 80.0
```

the script prints a blur warning:

```text
NOTIFICATION: Image is BLURRY. Adjust focus.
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
python .\3cam_autoBrightness.py
```

## Re-Enabling The Third Camera

When slave2 is available again, add this block back into `CAMERA_CONFIGS`:

```python
{
    "label": "Slave2 Cam",
    "serial": SLAVE2_SN,
    "folder": "Slave_cam2_images",
    "image_prefix": "Slave2Cam",
    "video": "Slave2_Cam.avi",
    "is_master": False,
},
```

After that, the same generic capture, focus check, saving, video, diagnostics, and cleanup logic will include slave2 automatically.

## Notes

- Existing image folders are not deleted automatically.
- New images may overwrite previous files with the same names.
- Camera cleanup is handled in a `finally` block.
- If a camera is missing, the script prints the missing serial number and exits.
