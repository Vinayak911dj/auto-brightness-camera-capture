import sys
import cv2
from PIL import Image
import gxipy as gx
import time
import os
import numpy as np
import shutil

# --- CONFIGURATION ---
NUM_FRAMES = 30
MASTER_SN = "FDN25100117"


def check_lens_focus(numpy_image, threshold=80.0): # Lowered to 80 based on your logs
    # 1. Processing
    gray = cv2.cvtColor(numpy_image, cv2.COLOR_RGB2GRAY)
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)

    # 2. Calculation
    score = cv2.Laplacian(blurred, cv2.CV_64F).var()

    # 3. Print the score
    print(f"Current Sharpness Score: {score:.2f}")

    # 4. Result logic
    if score < threshold:
        print(f" NOTIFICATION: Image is BLURRY ({score:.2f}). Adjust focus.")
        return False
    else:
        print(f"SUCCESS: Focus is correct (Score: {score:.2f})")
        return True

def set_calibration_brightness(cam):

    MAX_EXPOSURE = 30000.0 #for 30fps set up
    TARGET_WHITE = 200
    TOLERANCE = 5

    print("Pre-setting Image Quality for Calibration...")

    for i in range(20):
        # Flush the old frames
        while True:
            temp = cam.data_stream[0].get_image(timeout=1)
            if temp is None: break

        raw_frame = cam.data_stream[0].get_image(timeout=1000)
        if raw_frame is None: continue

        # 2. Measurement: 95th percentile ignores background/dark wall
        data = raw_frame.get_numpy_array()
        white_level = np.percentile(data, 95)

        cur_exp = cam.ExposureTime.get()
        cur_gain = cam.Gain.get()

        print(f"  Check {i + 1}: White Brightness = {white_level:.1f}")

        # 3. Success Condition
        if abs(white_level - TARGET_WHITE) < TOLERANCE:
            print(f"SUCCESS: Image Quality is Set")
            print(f"Final Exposure: {cur_exp:.0f}, Gain: {cur_gain:.1f}")
            return True

        # 4. Adjustment Logic
        ratio = TARGET_WHITE / max(white_level, 1)

        # Priority: Adjust Exposure first (cleaner), Gain second (noisier)
        if (cur_exp < MAX_EXPOSURE) or (ratio < 1.0):
            new_exp = min(max(cur_exp * ratio, 100.0), MAX_EXPOSURE)
            cam.ExposureTime.set(new_exp)
        else:
            new_gain = min(max(cur_gain * ratio, 0.0), 24.0)
            cam.Gain.set(new_gain)

        time.sleep(0.1)

    return False


# --- PREPARE DIRECTORIES ---
folder_name = 'Master_cam_images'
if os.path.exists(folder_name):
    shutil.rmtree(folder_name)
os.mkdir(folder_name)

# --- INITIALIZE DEVICE ---
device_manager = gx.DeviceManager()
dev_num, dev_info_list = device_manager.update_all_device_list()

if dev_num == 0:
    print("No camera detected.")
    sys.exit(1)

cam0 = device_manager.open_device_by_sn(MASTER_SN)
print(f'Connected to Master: {MASTER_SN}')

# --- CAMERA SETTINGS ---
# Use try-except for SDK enumeration safety
try:
    cam0.TriggerMode.set(gx.GxSwitchEntry.OFF)
    cam0.AcquisitionFrameRateMode.set(gx.GxSwitchEntry.ON)
    cam0.ExposureAuto.set(gx.GxAutoEntry.OFF)
    cam0.GainAuto.set(gx.GxAutoEntry.OFF)
    cam0.GammaMode.set(gx.GxSwitchEntry.OFF)
except AttributeError:
    cam0.TriggerMode.set(0)
    cam0.AcquisitionFrameRateMode.set(1)
    cam0.ExposureAuto.set(0)
    cam0.GainAuto.set(0)
    cam0.GammaMode.set(0)

cam0.Width.set(1400)
cam0.Height.set(1080)
cam0.AcquisitionFrameRate.set(30.0)
cam0.ExposureTime.set(2000.0)
cam0.Gain.set(1.0)
cam0.BlackLevel.set(0.0)
cam0.BalanceWhiteAuto.set(1)

# Buffer Management (100 is enough for 30 frames)
cam0.data_stream[0].set_acquisition_buffer_number(100)
cam0.stream_on()

# --- PHASE 1: BRIGHTNESS SETTING ---
if set_calibration_brightness(cam0):
    # Brightness is good, now check if we are in focus
    print("Checking focus...")

    # Grab one fresh frame to check clarity
    raw_check = cam0.data_stream[0].get_image(timeout=1000)
    if raw_check:
        img_check = raw_check.convert("RGB").get_numpy_array()

        # If blurry, you might want to stop the script here or just warn the user
        is_focused = check_lens_focus(img_check, threshold=80.0)

        if not is_focused:
            # You can choose to sys.exit(1) here if you want to force an adjustment
            print("Please fix the lens and restart the script.")

# --- PHASE 2: RECORDING ---
raw_buffer = []
print("Final Buffer Flush...")
while cam0.data_stream[0].get_image(timeout=1) is not None:
    pass

print(f"Capturing {NUM_FRAMES} frames...")
start_time = time.time()

for i in range(NUM_FRAMES):
    raw_frame = cam0.data_stream[0].get_image(timeout=100)
    if raw_frame and raw_frame.get_status() == gx.GxFrameStatusList.SUCCESS:
        raw_buffer.append(raw_frame)

print(f"Capture Finished. Total time: {time.time() - start_time:.4f}s")

# --- PHASE 3: SAVING ---
print("Saving Raw frames to JPG...")
for idx, raw in enumerate(raw_buffer):
    numpy_image = raw.convert("RGB").get_numpy_array()
    img = Image.fromarray(numpy_image)
    img.save(f'{folder_name}/MasterCam_img{idx + 1:04d}.jpg')

cam0.stream_off()
cam0.close_device()
print("Process is Completed.")