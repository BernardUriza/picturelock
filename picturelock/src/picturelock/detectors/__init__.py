from picturelock.detectors._base import KeyframeDetector
from picturelock.detectors.fixed_interval import FixedIntervalDetector
from picturelock.detectors.scene_change import SceneChangeDetector


def get_detector(name: str, scene_threshold: float = 0.4) -> KeyframeDetector:
    detectors: dict[str, type[KeyframeDetector]] = {
        "scene_change": SceneChangeDetector,
        "fixed_interval": FixedIntervalDetector,
    }
    if name not in detectors:
        raise ValueError(
            f"unknown detector '{name}'. options: {sorted(detectors)}"
        )
    if name == "scene_change":
        return SceneChangeDetector(threshold=scene_threshold)
    return detectors[name]()


__all__ = [
    "KeyframeDetector",
    "SceneChangeDetector",
    "FixedIntervalDetector",
    "get_detector",
]
