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
NUM_FRAMES = 30
FRAME_RATE = 30.0
INITIAL_EXPOSURE = 1000.0
INITIAL_GAIN = 1.0
MAX_EXPOSURE = 30000.0
MAX_GAIN = 24.0
BRIGHTNESS_ROI_SCALE = 0.6
FOCUS_LAPLACIAN_THRESHOLD = 20.0
FOCUS_TENENGRAD_THRESHOLD = 500.0
LIGHT_SOURCE_PRESET = 3  # Daylight
USE_HARDWARE_TRIGGER = True
MASTER_TRIGGER_OUTPUT_LINE = "LINE1"
MASTER_TRIGGER_OUTPUT_SOURCES = ("EXPOSUREACTIVE", "EXPOSURE_ACTIVE", "STROBE")
SLAVE_TRIGGER_INPUT_LINE = "LINE0"
SLAVE_TRIGGER_ACTIVATION = "RISINGEDGE"
MASTER_SN = "FDN25100117"
SLAVE1_SN = "FDN23120489"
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

        brightness = measure_visible_brightness(raw_frame.convert("RGB").get_numpy_array())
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


def measure_visible_brightness(numpy_image):
    gray = cv2.cvtColor(numpy_image, cv2.COLOR_RGB2GRAY)
    height, width = gray.shape
    roi_width = int(width * BRIGHTNESS_ROI_SCALE)
    roi_height = int(height * BRIGHTNESS_ROI_SCALE)
    x0 = (width - roi_width) // 2
    y0 = (height - roi_height) // 2
    roi = gray[y0:y0 + roi_height, x0:x0 + roi_width]
    return float(np.mean(roi))


def check_lens_focus(
    label,
    numpy_image,
    laplacian_threshold=FOCUS_LAPLACIAN_THRESHOLD,
    tenengrad_threshold=FOCUS_TENENGRAD_THRESHOLD,
):
    if numpy_image.ndim == 2:
        gray = numpy_image
    else:
        gray = cv2.cvtColor(numpy_image, cv2.COLOR_RGB2GRAY)

    laplacian_score = cv2.Laplacian(gray, cv2.CV_64F).var()
    sobel_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
    sobel_y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
    tenengrad_score = np.mean(sobel_x * sobel_x + sobel_y * sobel_y)

    print(
        f"{label}: Sharpness Score = {laplacian_score:.2f}, "
        f"Edge Score = {tenengrad_score:.2f}"
    )
    if laplacian_score < laplacian_threshold and tenengrad_score < tenengrad_threshold:
        print(f"{label}: NOTIFICATION: Image may be blurry. Adjust focus.")
        return False

    print(f"{label}: SUCCESS: Focus is correct.")
    return True


def is_successful_frame(raw_frame):
    return raw_frame is not None and raw_frame.get_status() == gx.GxFrameStatusList.SUCCESS


def get_enum_value(enum_name, entry_name):
    enum_class = getattr(gx, enum_name, None)
    if enum_class is None:
        return None
    return getattr(enum_class, entry_name, None)


def set_enum_feature(label, cam, feature_name, enum_name, entry_names):
    feature = getattr(cam, feature_name, None)
    if feature is None:
        print(f"{label}: WARNING: {feature_name} is not available.")
        return False

    for entry_name in entry_names:
        value = get_enum_value(enum_name, entry_name)
        if value is None:
            continue
        try:
            feature.set(value)
            print(f"{label}: {feature_name} set to {entry_name}.")
            return True
        except Exception as exc:
            print(f"{label}: WARNING: Could not set {feature_name} to {entry_name}: {exc}")

    print(f"{label}: WARNING: No supported value found for {feature_name}.")
    return False


def set_switch_feature(label, cam, feature_name, enabled):
    feature = getattr(cam, feature_name, None)
    if feature is None:
        print(f"{label}: WARNING: {feature_name} is not available.")
        return False

    enum_value = get_enum_value("GxSwitchEntry", "ON" if enabled else "OFF")
    for value in (enum_value, 1 if enabled else 0):
        if value is None:
            continue
        try:
            feature.set(value)
            print(f"{label}: {feature_name} set to {'ON' if enabled else 'OFF'}.")
            return True
        except Exception:
            continue

    print(f"{label}: WARNING: Could not set {feature_name}.")
    return False


def configure_hardware_trigger(config, cam):
    label = config["label"]
    if config["is_master"]:
        set_switch_feature(label, cam, "TriggerMode", False)
        set_enum_feature(
            label,
            cam,
            "LineSelector",
            "GxLineSelectorEntry",
            (MASTER_TRIGGER_OUTPUT_LINE,),
        )
        set_enum_feature(label, cam, "LineMode", "GxLineModeEntry", ("OUTPUT",))
        set_enum_feature(
            label,
            cam,
            "LineSource",
            "GxLineSourceEntry",
            MASTER_TRIGGER_OUTPUT_SOURCES,
        )
        return

    set_switch_feature(label, cam, "TriggerMode", True)
    set_enum_feature(
        label,
        cam,
        "TriggerSource",
        "GxTriggerSourceEntry",
        (SLAVE_TRIGGER_INPUT_LINE,),
    )
    set_enum_feature(
        label,
        cam,
        "TriggerActivation",
        "GxTriggerActivationEntry",
        (SLAVE_TRIGGER_ACTIVATION,),
    )


def configure_trigger_mode(config, cam):
    if USE_HARDWARE_TRIGGER:
        configure_hardware_trigger(config, cam)
    else:
        set_switch_feature(config["label"], cam, "TriggerMode", False)


def configure_white_balance(label, cam):
    try:
        cam.BalanceWhiteAuto.set(0)
        print(f"{label}: BalanceWhiteAuto set to OFF.")
    except Exception as exc:
        print(f"{label}: WARNING: Could not disable BalanceWhiteAuto: {exc}")

    try:
        cam.LightSourcePreset.set(LIGHT_SOURCE_PRESET)
        print(f"{label}: LightSourcePreset set to {LIGHT_SOURCE_PRESET} (Daylight).")
    except Exception as exc:
        print(f"{label}: WARNING: Could not set LightSourcePreset: {exc}")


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


def flush_camera_buffer(cam):
    while True:
        if cam.data_stream[0].get_image(timeout=1) is None:
            break


def get_camera_frame(label, cam, timeout=1000):
    raw_frame = cam.data_stream[0].get_image(timeout=timeout)
    if is_successful_frame(raw_frame):
        return raw_frame

    print(f"{label}: WARNING: Did not receive a valid triggered frame.")
    return None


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
            configure_trigger_mode(config, cam)
            configure_white_balance(config["label"], cam)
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
            flush_camera_buffer(cam)
            raw_check = get_camera_frame(config["label"], cam)
            if is_successful_frame(raw_check):
                check_lens_focus(config["label"], raw_check.convert("RGB").get_numpy_array())
            else:
                print(f"{config['label']}: Could not capture focus-check frame.")

        # --- PHASE 2: FLUSH & RECORD ---
        print("Flushing all buffers...")
        for _, cam in camera_slots:
            flush_camera_buffer(cam)

        raw_buffers = [[] for _ in camera_slots]
        print(f"Recording {len(camera_slots)}-camera burst as paired frames...")
        ts0 = time.time()
        for frame_idx in range(NUM_FRAMES):
            frame_pair = [
                get_camera_frame(config["label"], cam)
                for config, cam in camera_slots
            ]
            if all(raw_frame is not None for raw_frame in frame_pair):
                for idx, raw_frame in enumerate(frame_pair):
                    raw_buffers[idx].append(raw_frame)
            else:
                print(f"WARNING: Skipping incomplete frame pair {frame_idx + 1}.")

        print(f"Done. Captured in {time.time() - ts0:.2f}s")
        saved_counts = [
            f"{config['label']}: {len(raw_buffer)}"
            for config, raw_buffer in zip(CAMERA_CONFIGS, raw_buffers)
        ]
        print("Paired frames captured: " + ", ".join(saved_counts))
        if any(len(raw_buffer) < NUM_FRAMES for raw_buffer in raw_buffers):
            print(f"WARNING: Expected {NUM_FRAMES} paired frames, but fewer were captured.")
        if len({len(raw_buffer) for raw_buffer in raw_buffers}) > 1:
            print("WARNING: Master/slave saved frame counts differ.")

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

        # Stream delivered/lost diagnostics are intentionally disabled for this workflow.
        # Re-enable this block when debugging camera transport or buffer issues.
        # for config, cam in camera_slots:
        #     delivered = cam.data_stream[0].StreamDeliveredFrameCount.get()
        #     lost = cam.data_stream[0].StreamLostFrameCount.get()
        #     print(
        #         f"{config['label']}: Total Stream Delivered: {delivered}, "
        #         f"Stream Lost: {lost}"
        #     )
    finally:
        for config, cam in reversed(camera_slots):
            shutdown_camera(config["label"], cam)


if __name__ == "__main__":
    main()
