import sys
import cv2
import numpy as np
import gxipy as gx
import time
import os
from PIL import Image

# --- CONFIGURATION ---
TARGET_BRIGHTNESS = 120
TOLERANCE = 10
NUM_FRAMES = 720
FRAME_RATE = 30.0
INITIAL_EXPOSURE = 1000.0
INITIAL_GAIN = 1.0
MAX_EXPOSURE = 30000.0
MAX_GAIN = 24.0
FOCUS_THRESHOLD = 80.0
MASTER_SN = "FDN25100117"
SLAVE1_SN = "FDN25071778"
SLAVE2_SN = "FDN25050863"
CAMERA_CONFIGS = [
    {
        "label": "Master Cam",
        "serial": MASTER_SN,
        "folder": "Master_cam_images",
        "image_prefix": "MasterCam",
        "video": "Master_Cam.avi",
        "is_master": True,
    },
    {
        "label": "Slave1 Cam",
        "serial": SLAVE1_SN,
        "folder": "Slave_cam1_images",
        "image_prefix": "Slave1Cam",
        "video": "Slave1_Cam.avi",
        "is_master": False,
    },
    # Add Slave2 back here when the third camera is available for testing.
]


def run_auto_brightness(label, serial, cam):
    print(f"Calibrating {label} ({serial})...")
    cam.ExposureTime.set(INITIAL_EXPOSURE)
    cam.Gain.set(INITIAL_GAIN)
    for i in range(20):
        while cam.data_stream[0].get_image(timeout=1) is not None:
            pass

        raw_frame = cam.data_stream[0].get_image(timeout=1000)
        if not is_successful_frame(raw_frame):
            continue

        brightness = np.percentile(raw_frame.get_numpy_array(), 95)
        current_exposure = cam.ExposureTime.get()
        current_gain = cam.Gain.get()
        print(
            f"  Check {i + 1}: Brightness={brightness:.1f}, "
            f"Exposure={current_exposure:.0f}, Gain={current_gain:.1f}"
        )

        if abs(brightness - TARGET_BRIGHTNESS) < TOLERANCE:
            return current_exposure, current_gain

        ratio = TARGET_BRIGHTNESS / max(brightness, 1)
        if current_exposure < MAX_EXPOSURE or ratio < 1.0:
            new_exposure = min(max(current_exposure * ratio, 100.0), MAX_EXPOSURE)
            cam.ExposureTime.set(new_exposure)
        else:
            new_gain = min(max(current_gain * ratio, 0.0), MAX_GAIN)
            cam.Gain.set(new_gain)
        time.sleep(0.1)
    return cam.ExposureTime.get(), cam.Gain.get()


def check_lens_focus(label, numpy_image, threshold=FOCUS_THRESHOLD):
    gray = cv2.cvtColor(numpy_image, cv2.COLOR_RGB2GRAY)
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    score = cv2.Laplacian(blurred, cv2.CV_64F).var()

    print(f"{label}: Sharpness Score = {score:.2f}")
    if score < threshold:
        print(f"{label}: NOTIFICATION: Image is BLURRY. Adjust focus.")
        return False

    print(f"{label}: SUCCESS: Focus is correct.")
    return True


def is_successful_frame(raw_frame):
    return raw_frame and raw_frame.get_status() == gx.GxFrameStatusList.SUCCESS


def shutdown_camera(label, cam):
    if cam is None:
        return
    try:
        cam.stream_off()
    except Exception as exc:
        print(f"{label}: stream_off failed: {exc}")
    try:
        cam.close_device()
    except Exception as exc:
        print(f"{label}: close_device failed: {exc}")


def main():
    # --- PREPARE DIRECTORIES ---
    for config in CAMERA_CONFIGS:
        os.makedirs(config["folder"], exist_ok=True)

    # --- INITIALIZATION ---
    device_manager = gx.DeviceManager()
    dev_num, dev_info_list = device_manager.update_all_device_list()
    if dev_num == 0:
        print("No cameras detected.")
        sys.exit(1)

    available_serials = {info.get("sn") for info in dev_info_list if info.get("sn")}
    missing_cameras = [
        f"{config['label']} ({config['serial']})"
        for config in CAMERA_CONFIGS
        if config["serial"] not in available_serials
    ]
    if missing_cameras:
        print("Missing required camera(s): " + ", ".join(missing_cameras))
        print("Detected serials: " + ", ".join(sorted(available_serials)))
        sys.exit(1)

    camera_slots = [[config, None] for config in CAMERA_CONFIGS]

    try:
        for slot in camera_slots:
            config = slot[0]
            slot[1] = device_manager.open_device_by_sn(config["serial"])

        master_cam = next(cam for config, cam in camera_slots if config["is_master"])
        slave_cams = [cam for config, cam in camera_slots if not config["is_master"]]

        for config, cam in camera_slots:
            cam.TriggerMode.set(0 if config["is_master"] else 1)  # Master=Off, Slaves=On
            try:
                cam.ExposureAuto.set(gx.GxAutoEntry.OFF)
                cam.GainAuto.set(gx.GxAutoEntry.OFF)
            except AttributeError:
                cam.ExposureAuto.set(0)
                cam.GainAuto.set(0)
            cam.ExposureTime.set(INITIAL_EXPOSURE)
            cam.Gain.set(INITIAL_GAIN)
            cam.AcquisitionFrameRate.set(FRAME_RATE)
            cam.data_stream[0].set_acquisition_buffer_number(1000)
            cam.stream_on()

        # --- PHASE 1: CALIBRATE & SYNC ---
        master_config = next(config for config, _ in camera_slots if config["is_master"])
        final_exposure, final_gain = run_auto_brightness(
            master_config["label"],
            master_config["serial"],
            master_cam,
        )
        print(f"Syncing Slaves to Exposure: {final_exposure:.0f}, Gain: {final_gain:.2f}")
        for cam in slave_cams:
            cam.ExposureTime.set(final_exposure)
            cam.Gain.set(final_gain)

        # --- PHASE 1B: FOCUS CHECK ---
        print("Checking focus...")
        for config, cam in camera_slots:
            while cam.data_stream[0].get_image(timeout=1) is not None:
                pass
            raw_check = cam.data_stream[0].get_image(timeout=1000)
            if is_successful_frame(raw_check):
                check_lens_focus(config["label"], raw_check.convert("RGB").get_numpy_array())
            else:
                print(f"{config['label']}: Could not capture focus-check frame.")

        # --- PHASE 2: FLUSH & RECORD ---
        print("Flushing all buffers...")
        for _, cam in camera_slots:
            while True:
                if cam.data_stream[0].get_image(timeout=1) is None:
                    break

        raw_buffers = [[] for _ in camera_slots]
        print(f"Recording {len(camera_slots)}-camera burst...")
        ts0 = time.time()
        for _ in range(NUM_FRAMES):
            for idx, (_, cam) in enumerate(camera_slots):
                raw_frame = cam.data_stream[0].get_image(timeout=100)
                if is_successful_frame(raw_frame):
                    raw_buffers[idx].append(raw_frame)

        print(f"Done. Captured in {time.time() - ts0:.2f}s")

        # --- PHASE 3: POST-PROCESSING ---
        print("Processing Raw frames to RGB...")
        image_arrays = [
            [raw.convert("RGB").get_numpy_array() for raw in raw_buffer]
            for raw_buffer in raw_buffers
        ]

        # Save Images
        print("Saving images to folder...")
        for config, image_array in zip(CAMERA_CONFIGS, image_arrays):
            for idx, numpy_image in enumerate(image_array):
                img = Image.fromarray(numpy_image)
                filename = f"{config['image_prefix']}_img{idx + 1:04d}.jpg"
                img.save(os.path.join(config["folder"], filename))

        # Create Video
        for config, image_array in zip(CAMERA_CONFIGS, image_arrays):
            if image_array:
                height, width, _ = image_array[0].shape
                video = cv2.VideoWriter(config["video"], cv2.VideoWriter_fourcc(*'XVID'), FRAME_RATE, (width, height))
                for frame in image_array:
                    video.write(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
                video.release()
                print(f"{config['label']} video saved as: {config['video']}")

        # --- ERROR CHECKING ---
        for config, cam in camera_slots:
            delivered = cam.data_stream[0].StreamDeliveredFrameCount.get()
            lost = cam.data_stream[0].StreamLostFrameCount.get()
            print(f"{config['label']}: Stream Delivered: {delivered}, Stream Lost: {lost}")
    finally:
        for config, cam in reversed(camera_slots):
            shutdown_camera(config["label"], cam)


if __name__ == "__main__":
    main()
