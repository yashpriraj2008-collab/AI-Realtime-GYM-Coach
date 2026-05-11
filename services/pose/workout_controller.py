from __future__ import annotations

from streamlit_webrtc import WebRtcMode, webrtc_streamer

from services.tracking.metrics import sync_metrics_update
from services.vision.exercise_video_processor import ExerciseVideoProcessor


def run_workout_webrtc(*, key: str = "exercise") -> object:
    """
    Run Streamlit WebRTC workout pipeline and sync metrics into session_state.

    Returns the webrtc context object from streamlit-webrtc (used by sync_metrics_update).
    """
    context = webrtc_streamer(
        key=key,
        mode=WebRtcMode.SENDRECV,
        rtc_configuration={"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]},
        video_processor_factory=ExerciseVideoProcessor,
        media_stream_constraints={"video": True, "audio": False},
        async_processing=True,
    )

    # Sync must happen after webrtc_streamer creates the context.
    sync_metrics_update(context)
    return context
