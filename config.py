from dataclasses import dataclass


@dataclass(frozen=True)
class BrightnessConfig:
    target: float = 120.0
    tolerance: float = 10.0
    initial_exposure: float = 1000.0
    initial_gain: float = 1.0
    max_exposure: float = 30000.0
    max_gain: float = 24.0
    roi_scale: float = 0.6
    max_checks: int = 20


@dataclass(frozen=True)
class FocusConfig:
    laplacian_threshold: float = 20.0
    tenengrad_threshold: float = 500.0


@dataclass(frozen=True)
class TriggerConfig:
    use_hardware_trigger: bool = True
    master_output_line: str = "LINE1"
    master_output_sources: tuple[str, ...] = ("EXPOSUREACTIVE", "EXPOSURE_ACTIVE", "STROBE")
    slave_input_line: str = "LINE0"
    slave_activation: str = "RISINGEDGE"


@dataclass(frozen=True)
class CameraConfig:
    label: str
    serial: str
    folder: str
    image_prefix: str
    video: str
    is_master: bool = False


@dataclass(frozen=True)
class CaptureConfig:
    num_frames: int = 30
    frame_rate: float = 30.0
    light_source_preset: int = 3
    brightness: BrightnessConfig = BrightnessConfig()
    focus: FocusConfig = FocusConfig()
    trigger: TriggerConfig = TriggerConfig()
    cameras: tuple[CameraConfig, ...] = (
        CameraConfig(
            label="Master Cam",
            serial="FDN25100117",
            folder="Master_cam_images",
            image_prefix="MasterCam",
            video="Master_Cam.avi",
            is_master=True,
        ),
        CameraConfig(
            label="Slave1 Cam",
            serial="FDN23120489",
            folder="Slave_cam1_images",
            image_prefix="Slave1Cam",
            video="Slave1_Cam.avi",
        ),
    )


DEFAULT_CONFIG = CaptureConfig()
