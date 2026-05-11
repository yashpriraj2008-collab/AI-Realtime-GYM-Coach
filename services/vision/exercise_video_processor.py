from __future__ import annotations

import logging
import threading
import time
from typing import Any, Optional

import av
import cv2
import mediapipe as mp  # type: ignore[reportMissingImports]
from streamlit_webrtc import VideoProcessorBase

from core.base_exercise import BaseExercise
from detectors.biceps_curl import BicepsCurlDetector
from detectors.lunges import LungesDetector
from detectors.pushup import PushUpDetector
from detectors.shoulder_press import ShoulderPressDetector
from detectors.squat import SquatDetector
from services.config.paths import model_path, validate_model_file
from services.config.workout_config import POSE_CONNECTIONS
from services.core.logger import get_logger

logger = get_logger(__name__, level=logging.INFO)


def _extract_form_from_detector_metrics(metrics: dict[str, Any]) -> str:
    # Prefer any "*_status" / "*Status" string fields produced by detectors.
    for k, v in metrics.items():
        if not isinstance(v, str):
            continue
        lk = k.lower()
        if lk.endswith("_status") or "status" in lk:
            return v
    # Fallback: if the detector provides an obvious form field.
    form = metrics.get("form")
    if isinstance(form, str) and form.strip():
        return form.strip()
    return "N/A"


class ExerciseVideoProcessor(VideoProcessorBase):
    """
    Streamlit-WebRTC processor.

    Goals:
    - Stabilize MediaPipe Tasks API parsing
    - Throttle CPU usage (~15 FPS)
    - Never crash the WebRTC thread (overlay errors + keep streaming)
    - Always provide a normalized metrics dict
    """

    MAX_FPS = 15.0
    RESIZE_MAX_W = 640
    RESIZE_MAX_H = 480

    MIN_LANDMARK_VISIBILITY = 0.65
    MIN_REP_COOLDOWN_SEC = 0.25

    # Global latest metrics (so UI can read without depending on webrtc context internals)
    _global_lock = threading.Lock()
    _global_latest_metrics: Optional[dict[str, Any]] = None

    def __init__(self):
        self._lock = threading.Lock()
        self._latest_metrics: Optional[dict[str, Any]] = None
        self._exercise_type = "Squats"

        self._pose_detector = None
        self._drawing = None
        self._model_error: Optional[str] = None

        self._last_processed_ts = 0.0

        # Rep de-dup / smoothing state
        self._last_seen_rep_counts: dict[str, int] = {}
        self._last_rep_increment_ts: dict[str, float] = {}

        self._detectors: dict[str, BaseExercise] = {
            "Squats": SquatDetector(),
            "Push-ups": PushUpDetector(),
            "Biceps Curls (Dumbbell)": BicepsCurlDetector(),
            "Shoulder Press": ShoulderPressDetector(),
            "Lunges": LungesDetector(),
        }

        self._init_pose_detector()

    @classmethod
    def get_global_latest_metrics(cls) -> Optional[dict[str, Any]]:
        with cls._global_lock:
            return None if cls._global_latest_metrics is None else cls._global_latest_metrics.copy()

    def _set_latest_metrics(self, metrics: dict[str, Any]) -> None:
        with self._lock:
            self._latest_metrics = metrics.copy()
        with self._global_lock:
            self.__class__._global_latest_metrics = metrics.copy()

    def _safe_return_frame(self, img, *, format_str: str = "bgr24") -> av.VideoFrame:
        # Pyright may complain about MatLike; runtime needs uint8.
        if getattr(img, "dtype", None) != "uint8":
            img = img.astype("uint8")
        return av.VideoFrame.from_ndarray(img, format=format_str)

    def _init_pose_detector(self) -> None:
        """Initialize MediaPipe PoseLandmarker safely."""
        try:
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
            from mediapipe.tasks.python.vision import PoseLandmarker

            task_file = model_path("pose_landmarker_full.task")
            validate_model_file(task_file)

            base_options = mp_python.BaseOptions(model_asset_path=str(task_file))
            options = vision.PoseLandmarkerOptions(
                base_options=base_options,
                output_segmentation_masks=False,
            )
            self._pose_detector = PoseLandmarker.create_from_options(options)

            # Drawing utilities for drawing landmark protos.
            self._drawing = mp.solutions.drawing_utils  # type: ignore[attr-defined]

            logger.info("MediaPipe PoseLandmarker initialized")
        except Exception as e:
            self._model_error = f"PoseLandmarker init failed: {e}"
            logger.exception("PoseLandmarker initialization failed")
            self._pose_detector = None
            self._drawing = None

    # WebRTC lifecycle hooks (prevents stuck threads on hot reload)
    def on_unload(self) -> None:
        with self._lock:
            self._pose_detector = None
            self._drawing = None

    def set_exercise(self, exercise_type: str) -> None:
        with self._lock:
            self._exercise_type = exercise_type

    def get_exercise(self) -> str:
        with self._lock:
            return self._exercise_type

    def transform(self, frame: av.VideoFrame) -> av.VideoFrame:
        return self.recv(frame)

    def _normalize_metrics(
        self, *, detector_metrics: dict[str, Any], reps: int, pose_detected: bool
    ) -> dict[str, Any]:
        form = _extract_form_from_detector_metrics(detector_metrics)
        feedback = "N/A"  # produced by VoicePipeline (LLM) elsewhere

        return {
            "reps": int(reps),
            "form": form,
            "feedback": feedback,
            "pose_detected": bool(pose_detected),
            # Pass through detector metrics for UI + voice logic:
            **detector_metrics,
        }

    def _apply_rep_dedup(
        self, *, exercise_type: str, raw_reps: int, now: float
    ) -> int:
        last_reps = self._last_seen_rep_counts.get(exercise_type, 0)
        if raw_reps < last_reps:
            self._last_seen_rep_counts[exercise_type] = raw_reps
            return raw_reps

        if raw_reps == last_reps:
            return last_reps

        prev_inc_ts = self._last_rep_increment_ts.get(exercise_type, 0.0)
        if now - prev_inc_ts < self.MIN_REP_COOLDOWN_SEC:
            return last_reps

        self._last_seen_rep_counts[exercise_type] = raw_reps
        self._last_rep_increment_ts[exercise_type] = now
        return raw_reps

    def recv(self, frame: av.VideoFrame) -> av.VideoFrame:
        img = frame.to_ndarray(format="bgr24")

        try:
            # FPS throttling (~15 FPS)
            now = time.time()
            min_dt = 1.0 / self.MAX_FPS
            if now - self._last_processed_ts < min_dt:
                return self._safe_return_frame(img)
            self._last_processed_ts = now

            # Resize before inference (max 640x480) to reduce CPU/GPU load.
            h, w = img.shape[:2]
            scale = min(
                self.RESIZE_MAX_W / max(w, 1),
                self.RESIZE_MAX_H / max(h, 1),
                1.0,
            )
            if scale < 1.0:
                new_w = max(1, int(w * scale))
                new_h = max(1, int(h * scale))
                img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

            # Convert frame for the Tasks API (RGB / SRGB)
            rgb_frame = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

            if self._pose_detector is None or self._drawing is None:
                error_text = self._model_error or "PoseLandmarker not initialized"
                cv2.putText(
                    img,
                    "Pose init failed",
                    (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 0, 255),
                    2,
                    cv2.LINE_AA,
                )
                cv2.putText(
                    img,
                    error_text.replace("\n", " ")[:120],
                    (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 0, 255),
                    2,
                    cv2.LINE_AA,
                )
                self._set_latest_metrics(
                    {
                        "reps": 0,
                        "form": "N/A",
                        "feedback": "N/A",
                        "pose_detected": False,
                        "error": error_text[:120],
                    }
                )
                return self._safe_return_frame(img)

            result = self._pose_detector.detect(mp_image)

            pose_landmarks = getattr(result, "pose_landmarks", None)

            # No person / no landmarks
            if pose_landmarks is None or len(pose_landmarks) == 0:
                for det in self._detectors.values():
                    try:
                        det.reset()
                    except Exception:
                        logger.exception("Detector reset failed (no person)")
                self._last_seen_rep_counts.clear()
                self._last_rep_increment_ts.clear()

                self._set_latest_metrics(
                    {
                        "reps": 0,
                        "form": "N/A",
                        "feedback": "N/A",
                        "pose_detected": False,
                    }
                )
                cv2.putText(
                    img,
                    "No Person Detected",
                    (10, 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.9,
                    (0, 0, 255),
                    2,
                    cv2.LINE_AA,
                )
                return self._safe_return_frame(img)

            # Tasks API landmark handling:
            landmarks_proto = pose_landmarks[0]
            landmark_points = getattr(landmarks_proto, "landmark", None)
            if not landmark_points:
                for det in self._detectors.values():
                    try:
                        det.reset()
                    except Exception:
                        logger.exception("Detector reset failed (no landmark_points)")
                self._last_seen_rep_counts.clear()
                self._last_rep_increment_ts.clear()

                self._set_latest_metrics(
                    {
                        "reps": 0,
                        "form": "N/A",
                        "feedback": "N/A",
                        "pose_detected": False,
                    }
                )
                cv2.putText(
                    img,
                    "Low Visibility",
                    (10, 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.9,
                    (0, 0, 255),
                    2,
                    cv2.LINE_AA,
                )
                return self._safe_return_frame(img)

            # Pose confidence threshold:
            visibilities = [lm.visibility for lm in landmark_points]
            mean_vis = float(sum(visibilities) / max(len(visibilities), 1))

            if mean_vis < self.MIN_LANDMARK_VISIBILITY:
                for det in self._detectors.values():
                    try:
                        det.reset()
                    except Exception:
                        logger.exception("Detector reset failed (low visibility)")
                self._last_seen_rep_counts.clear()
                self._last_rep_increment_ts.clear()

                self._set_latest_metrics(
                    {
                        "reps": 0,
                        "form": "N/A",
                        "feedback": "N/A",
                        "pose_detected": False,
                    }
                )
                cv2.putText(
                    img,
                    "Low Visibility",
                    (10, 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.9,
                    (0, 0, 255),
                    2,
                    cv2.LINE_AA,
                )
                return self._safe_return_frame(img)

            # Draw landmarks
            landmark_spec = self._drawing.DrawingSpec(
                color=(255, 0, 0), thickness=-1, circle_radius=4
            )
            connection_spec = self._drawing.DrawingSpec(
                color=(0, 255, 0), thickness=2
            )
            self._drawing.draw_landmarks(
                img,
                landmarks_proto,
                connections=POSE_CONNECTIONS,
                landmark_drawing_spec=landmark_spec,
                connection_drawing_spec=connection_spec,
            )

            # Detector metrics
            ex_type = self.get_exercise()
            detector = self._detectors.get(ex_type)
            if detector is None:
                detector_metrics: dict[str, Any] = {}
                reps = 0
            else:
                detector_metrics = detector.process(landmark_points) or {}
                raw_reps = detector_metrics.get("reps", 0)
                reps = self._apply_rep_dedup(
                    exercise_type=ex_type, raw_reps=int(raw_reps), now=now
                )

            normalized = self._normalize_metrics(
                detector_metrics=detector_metrics, reps=reps, pose_detected=True
            )
            self._set_latest_metrics(normalized)

            cv2.putText(
                img,
                "Pose Detected",
                (10, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.9,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )
            return self._safe_return_frame(img)

        except Exception as e:
            logger.exception("Frame processing failed")
            try:
                cv2.putText(
                    img,
                    "Processing Error",
                    (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1,
                    (0, 0, 255),
                    2,
                )
            except Exception:
                pass

            self._set_latest_metrics(
                {
                    "reps": 0,
                    "form": "N/A",
                    "feedback": "N/A",
                    "pose_detected": False,
                    "error": str(e)[:120],
                }
            )
            return self._safe_return_frame(img)
