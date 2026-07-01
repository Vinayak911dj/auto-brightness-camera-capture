import os
import sys
import time

import gxipy as gx
from PIL import Image

from autobrightness import BrightnessCalibrator
from blur_check import FocusChecker
from config import BrightnessConfig, CameraConfig, CaptureConfig, DEFAULT_CONFIG


class GalaxyCamera:
    def __init__(self, config: CameraConfig, camera):
        self.config = config
        self.camera = camera

    @property
    def label(self):
        return self.config.label

    @property
    def is_master(self):
        return self.config.is_master

    def configure(self, capture_config: CaptureConfig):
        self._configure_trigger(capture_config)
        self._configure_white_balance(capture_config.light_source_preset)
        self._disable_auto_exposure_gain()

        brightness = capture_config.brightness
        self.camera.ExposureTime.set(brightness.initial_exposure)
        self.camera.Gain.set(brightness.initial_gain)
        self.camera.AcquisitionFrameRate.set(capture_config.frame_rate)
        self.camera.data_stream[0].set_acquisition_buffer_number(1000)

    def stream_on(self):
        self.camera.stream_on()

    def shutdown(self):
        try:
            self.camera.stream_off()
        except Exception as exc:
            print(f"{self.label}: stream_off failed: {exc}")
        try:
            self.camera.close_device()
        except Exception as exc:
            print(f"{self.label}: close_device failed: {exc}")

    def flush_buffer(self):
        while True:
            if self.camera.data_stream[0].get_image(timeout=1) is None:
                break

    def get_frame(self, timeout=1000):
        raw_frame = self.camera.data_stream[0].get_image(timeout=timeout)
        if is_successful_frame(raw_frame):
            return raw_frame

        print(f"{self.label}: WARNING: Did not receive a valid triggered frame.")
        return None

    def set_exposure_gain(self, exposure, gain):
        self.camera.ExposureTime.set(exposure)
        self.camera.Gain.set(gain)

    def get_exposure_gain(self):
        return self.camera.ExposureTime.get(), self.camera.Gain.get()

    def reset_calibration_values(self, brightness: BrightnessConfig):
        self.set_exposure_gain(brightness.initial_exposure, brightness.initial_gain)

    def _disable_auto_exposure_gain(self):
        try:
            self.camera.ExposureAuto.set(gx.GxAutoEntry.OFF)
            self.camera.GainAuto.set(gx.GxAutoEntry.OFF)
        except AttributeError:
            self.camera.ExposureAuto.set(0)
            self.camera.GainAuto.set(0)

    def _configure_trigger(self, capture_config: CaptureConfig):
        trigger = capture_config.trigger
        if not trigger.use_hardware_trigger:
            set_switch_feature(self.label, self.camera, "TriggerMode", False)
            return

        if self.is_master:
            set_switch_feature(self.label, self.camera, "TriggerMode", False)
            set_enum_feature(
                self.label,
                self.camera,
                "LineSelector",
                "GxLineSelectorEntry",
                (trigger.master_output_line,),
            )
            set_enum_feature(self.label, self.camera, "LineMode", "GxLineModeEntry", ("OUTPUT",))
            set_enum_feature(
                self.label,
                self.camera,
                "LineSource",
                "GxLineSourceEntry",
                trigger.master_output_sources,
            )
            return

        set_switch_feature(self.label, self.camera, "TriggerMode", True)
        set_enum_feature(
            self.label,
            self.camera,
            "TriggerSource",
            "GxTriggerSourceEntry",
            (trigger.slave_input_line,),
        )
        set_enum_feature(
            self.label,
            self.camera,
            "TriggerActivation",
            "GxTriggerActivationEntry",
            (trigger.slave_activation,),
        )

    def _configure_white_balance(self, light_source_preset):
        try:
            self.camera.BalanceWhiteAuto.set(0)
            print(f"{self.label}: BalanceWhiteAuto set to OFF.")
        except Exception as exc:
            print(f"{self.label}: WARNING: Could not disable BalanceWhiteAuto: {exc}")

        try:
            self.camera.LightSourcePreset.set(light_source_preset)
            print(f"{self.label}: LightSourcePreset set to {light_source_preset} (Daylight).")
        except Exception as exc:
            print(f"{self.label}: WARNING: Could not set LightSourcePreset: {exc}")


class CaptureSession:
    def __init__(self, config: CaptureConfig):
        self.config = config
        self.device_manager = gx.DeviceManager()
        self.cameras = []

    def run(self):
        self.prepare_directories()

        try:
            self.open_cameras()
            self.configure_and_start_cameras()
            self.calibrate_and_sync_slaves()
            self.check_focus()
            raw_buffers = self.record_paired_frames()
            self.save_images(raw_buffers)
        finally:
            self.shutdown_cameras()

    def prepare_directories(self):
        for config in self.config.cameras:
            os.makedirs(config.folder, exist_ok=True)

    def open_cameras(self):
        dev_num, dev_info_list = self.device_manager.update_all_device_list()
        if dev_num == 0:
            print("No cameras detected.")
            sys.exit(1)

        available_serials = {info.get("sn") for info in dev_info_list if info.get("sn")}
        missing_cameras = [
            f"{config.label} ({config.serial})"
            for config in self.config.cameras
            if config.serial not in available_serials
        ]
        if missing_cameras:
            print("Missing required camera(s): " + ", ".join(missing_cameras))
            print("Detected serials: " + ", ".join(sorted(available_serials)))
            sys.exit(1)

        self.cameras = [
            GalaxyCamera(config, self.device_manager.open_device_by_sn(config.serial))
            for config in self.config.cameras
        ]

    def configure_and_start_cameras(self):
        for camera in self.cameras:
            camera.configure(self.config)
            camera.stream_on()

    def calibrate_and_sync_slaves(self):
        master = self.master_camera()
        final_exposure, final_gain = BrightnessCalibrator(self.config.brightness).run(master)

        print(f"Syncing Slaves to Exposure: {final_exposure:.0f}, Gain: {final_gain:.2f}")
        for camera in self.slave_cameras():
            camera.set_exposure_gain(final_exposure, final_gain)

    def check_focus(self):
        print("Checking focus...")
        focus_checker = FocusChecker(self.config.focus)
        for camera in self.cameras:
            camera.flush_buffer()
            raw_check = camera.get_frame()
            if is_successful_frame(raw_check):
                focus_checker.check(camera.label, raw_check.convert("RGB").get_numpy_array())
            else:
                print(f"{camera.label}: Could not capture focus-check frame.")

    def record_paired_frames(self):
        print("Flushing all buffers...")
        for camera in self.cameras:
            camera.flush_buffer()

        raw_buffers = [[] for _ in self.cameras]
        print(f"Recording {len(self.cameras)}-camera burst as paired frames...")
        ts0 = time.time()

        for frame_idx in range(self.config.num_frames):
            frame_pair = [camera.get_frame() for camera in self.cameras]
            if all(raw_frame is not None for raw_frame in frame_pair):
                for idx, raw_frame in enumerate(frame_pair):
                    raw_buffers[idx].append(raw_frame)
            else:
                print(f"WARNING: Skipping incomplete frame pair {frame_idx + 1}.")

        print(f"Done. Captured in {time.time() - ts0:.2f}s")
        self.print_pair_counts(raw_buffers)
        return raw_buffers

    def print_pair_counts(self, raw_buffers):
        saved_counts = [
            f"{camera.label}: {len(raw_buffer)}"
            for camera, raw_buffer in zip(self.cameras, raw_buffers)
        ]
        print("Paired frames captured: " + ", ".join(saved_counts))
        if any(len(raw_buffer) < self.config.num_frames for raw_buffer in raw_buffers):
            print(f"WARNING: Expected {self.config.num_frames} paired frames, but fewer were captured.")
        if len({len(raw_buffer) for raw_buffer in raw_buffers}) > 1:
            print("WARNING: Master/slave saved frame counts differ.")

    def save_images(self, raw_buffers):
        print("Processing Raw frames to RGB...")
        image_arrays = [
            [raw.convert("RGB").get_numpy_array() for raw in raw_buffer]
            for raw_buffer in raw_buffers
        ]

        print("Saving images to folder...")
        for config, image_array in zip(self.config.cameras, image_arrays):
            for idx, numpy_image in enumerate(image_array):
                img = Image.fromarray(numpy_image)
                filename = f"{config.image_prefix}_img{idx + 1:04d}.jpg"
                img.save(os.path.join(config.folder, filename))

    def shutdown_cameras(self):
        for camera in reversed(self.cameras):
            camera.shutdown()

    def master_camera(self):
        return next(camera for camera in self.cameras if camera.is_master)

    def slave_cameras(self):
        return [camera for camera in self.cameras if not camera.is_master]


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


if __name__ == "__main__":
    CaptureSession(DEFAULT_CONFIG).run()
