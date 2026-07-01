import time

import cv2
import numpy as np


class BrightnessCalibrator:
    def __init__(self, config):
        self.config = config

    def run(self, camera):
        print(f"Calibrating {camera.label} ({camera.config.serial})...")
        camera.reset_calibration_values(self.config)

        for idx in range(self.config.max_checks):
            camera.flush_buffer()
            raw_frame = camera.get_frame()
            if raw_frame is None:
                continue

            brightness = self.measure_visible_brightness(raw_frame.convert("RGB").get_numpy_array())
            current_exposure, current_gain = camera.get_exposure_gain()
            print(
                f"  Check {idx + 1}: Brightness={brightness:.1f}, "
                f"Exposure={current_exposure:.0f}, Gain={current_gain:.1f}"
            )

            if abs(brightness - self.config.target) < self.config.tolerance:
                return current_exposure, current_gain

            ratio = self.config.target / max(brightness, 1)
            if current_exposure < self.config.max_exposure or ratio < 1.0:
                new_exposure = min(max(current_exposure * ratio, 100.0), self.config.max_exposure)
                camera.camera.ExposureTime.set(new_exposure)
            else:
                new_gain = min(max(current_gain * ratio, 0.0), self.config.max_gain)
                camera.camera.Gain.set(new_gain)
            time.sleep(0.1)

        return camera.get_exposure_gain()

    def measure_visible_brightness(self, numpy_image):
        gray = cv2.cvtColor(numpy_image, cv2.COLOR_RGB2GRAY)
        height, width = gray.shape
        roi_width = int(width * self.config.roi_scale)
        roi_height = int(height * self.config.roi_scale)
        x0 = (width - roi_width) // 2
        y0 = (height - roi_height) // 2
        roi = gray[y0:y0 + roi_height, x0:x0 + roi_width]
        return float(np.mean(roi))
