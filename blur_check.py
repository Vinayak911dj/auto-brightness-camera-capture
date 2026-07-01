import cv2
import numpy as np


class FocusChecker:
    def __init__(self, config):
        self.config = config

    def check(self, label, numpy_image):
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
        if (
            laplacian_score < self.config.laplacian_threshold
            and tenengrad_score < self.config.tenengrad_threshold
        ):
            print(f"{label}: NOTIFICATION: Image may be blurry. Adjust focus.")
            return False

        print(f"{label}: SUCCESS: Focus is correct.")
        return True
