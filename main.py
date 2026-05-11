import streamlit as st
import os
import time
import pandas as pd
from services.auth.login_wall import render_login_wall
from services.state.session_defaults import initial_session_defaults
from services.config.workout_config import EXERCISE_OPTIONS
from services.ui.style_loader import load_css, inject_local_font, inject_webrtc_styles
from services.persistence.exercise_repository import init_db
from services.pose.workout_controller import run_workout_webrtc
from services.persistence.exercise_repository import get_users_exercises
from groq import Groq
from services.coaching.llm import LLMCoach
from services.coaching.tts import TextToSpeech
from services.coaching.voice_pipeline import VoicePipeline, autoplay_audio
from services.core.logger import get_logger

logger = get_logger(__name__)


def main():
    st.set_page_config(
        page_icon="🏋️‍♀️",
        page_title="AI Real-time GYM Coach",
        initial_sidebar_state="expanded",
        layout="centered"
    )

    load_css(os.path.join(os.getcwd(), "static", "style.css"))
    inject_local_font(os.path.join(os.getcwd(), "static", "AdobeClean.otf"), "AdobeClean")

    init_db()

    if not render_login_wall():
        return

    initial_session_defaults()

    if "voice_pipeline" not in st.session_state:
        try:
            api_key = os.environ.get("GROQ_API_KEY", "")

            if not api_key and hasattr(st, "secrets") and "GROQ_API_KEY" in st.secrets:
                api_key = st.secrets["GROQ_API_KEY"]

            if not api_key:
                raise ValueError("Missing GROQ_API_KEY")

            groq_client = Groq(api_key=api_key)
            llm_coach = LLMCoach(groq_client)
            tts = TextToSpeech()
            st.session_state.voice_pipeline = VoicePipeline(llm_coach, tts)
        except Exception:
            logger.exception("Failed to initialize Groq voice pipeline")
            st.session_state.voice_pipeline = None

    workout_started = st.session_state.get("workout_started", False)



    with st.sidebar:
        st.title("💌‍♂️‍♀️ Yash AI Coach")

        if st.session_state.username:
            st.caption(f"👤 Login as {st.session_state.username}")

        st.divider()

        st.subheader("Workout Plan")

        if not workout_started:
            plan_exercise = st.selectbox("Exercise", options=EXERCISE_OPTIONS, key="plan_exercise")

            plan_sets = st.number_input("Sets", min_value=0, max_value=50, key="plan_sets", step=1)

            plan_reps = st.number_input("Reps per Set", min_value=0, max_value=50, key="plan_reps", step=1)

            st.markdown("")

            start_session_button = st.button(
                "Start Workout",
                use_container_width=True,
                key="start_session_button",
            )

            if start_session_button:
                st.session_state.exercise_type = plan_exercise
                st.session_state.target_sets = int(plan_sets)
                st.session_state.reps_per_set = int(plan_reps)
                st.session_state.reps = 0
                st.session_state.workout_started = True
                st.session_state.set_cycle_started_at = time.time()
                st.session_state.last_saved_sets_completed = 0


                if st.session_state.voice_pipeline:
                    result = st.session_state.voice_pipeline.process_event(
                        event="workout_started",
                        exercise=plan_exercise,
                        metrics={},
                    )

                    if result:
                        st.session_state.audio_to_play, st.session_state.coach_feedback = result

                st.session_state.last_notified_sets_completed = 0
                st.session_state.last_notified_workout_complete = False
                st.rerun()

        else:
            exercise = st.session_state.get("exercise_type")
            sets = st.session_state.get("target_sets")
            reps = st.session_state.get("reps_per_set")

            st.info(f"**{exercise}** -- {sets} Sets / {reps} Reps")

            end_session_button = st.button(
                "End Workout",
                key="end_session_button",
                use_container_width=True,
            )

            if end_session_button:
                st.session_state.workout_started = False

                if st.session_state.voice_pipeline:
                    result = st.session_state.voice_pipeline.process_event(
                        event="workout_completed",
                        exercise=exercise,
                        metrics={},
                    )

                    if result:
                        st.session_state.audio_to_play, st.session_state.coach_feedback = result

                st.rerun()

        if workout_started:
            st.divider()

            exercise = st.session_state.get("exercise_type")
            total_reps = st.session_state.get("reps")
            current_set_reps = st.session_state.get("current_set_reps")
            reps_per_set = st.session_state.get("reps_per_set")
            sets_completed = st.session_state.get("sets_completed")
            target_sets = st.session_state.get("target_sets")

            st.subheader("Progress")

            st.metric("Total Reps", f"{total_reps}")
            st.metric("Current Set Reps", f"{current_set_reps} / {reps_per_set}")
            st.metric("Sets Completed", f"{sets_completed} / {target_sets}")

            st.divider()

            if exercise == "Squats":
                st.subheader("Squat Metrics")
                st.metric("Knee Angle", f"{st.session_state.knee_angle}°")
                st.metric("Back Angle", f"{st.session_state.back_angle}°")
                st.metric("Depth Status", st.session_state.depth_status)

            elif exercise == "Push-ups":
                st.subheader("Push-up Metrics")
                st.metric("Elbow Angle", f"{st.session_state.elbow_angle}°")
                st.metric("Body Alignment", st.session_state.body_alignment)
                st.metric("Hip Position", st.session_state.hip_status)

            elif exercise == "Biceps Curls (Dumbbell)":
                st.subheader("Curl Metrics")
                st.metric("Elbow Angle", f"{st.session_state.elbow_angle}°")
                st.metric("Shoulder Stability", st.session_state.shoulder_status)
                st.metric("Swing Detection", st.session_state.swing_status)

            elif exercise == "Shoulder Press":
                st.subheader("Shoulder Press Metrics")
                st.metric("Elbow Angle", f"{st.session_state.elbow_angle}°")
                st.metric("Arm Extension", st.session_state.extension_status)
                st.metric("Back Arch", st.session_state.back_arch_status)

            elif exercise == "Lunges":
                st.subheader("Lunge Metrics")
                st.metric("Front Knee Angle", f"{st.session_state.front_knee_angle}°")
                st.metric("Torso Angle", f"{st.session_state.torso_angle}°")
                st.metric("Balance Status", st.session_state.balance_status)

    st.title("AI Real-time GYM Coach")
    st.markdown("#### Real-time pose detection with proactive AI voice coaching")

    # Lightweight attendance-only chatbot (must never break the app)
    try:
        from services.ui.attendance_chatbot import render_attendance_chatbot
        render_attendance_chatbot()
    except Exception:
        pass

    if st.session_state.get("audio_to_play"):
        autoplay_audio(st.session_state.audio_to_play)

    if st.session_state.get("coach_feedback"):
        st.markdown("")
        st.success(f"🤖 **Coach:** {st.session_state.coach_feedback}")

    if not workout_started:
        st.markdown(
            """
            <div style="
                border: 10px dashed #444;
                border-radius: 0px;
                padding: 48px 32px;
                text-align: center;
                color: #888;
                margin-top: 32px;
                margin-bottom: 32px;
            ">
                <h2 style="color:#ccc; margin-bottom:8px;">👆 Set your workout plan</h2>
                <p style="font-size:1.05rem;">
                    Choose your exercise, sets and reps in the sidebar,<br>
                    then click <strong>Start Workout</strong> to activate the camera and AI coach.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        # Webcam UI
        colL, colFeed, colR = st.columns([1, 2, 1])

        with colFeed:
            st.markdown(
                """
                <div style="
                  border-radius: 16px;
                  overflow: hidden;
                  box-shadow: 0 12px 30px rgba(0,0,0,0.40);
                  border: 1px solid rgba(255,255,255,0.10);
                  padding: 0px;
                  background: rgba(17,21,32,0.6);
                ">
                </div>
                """,
                unsafe_allow_html=True,
            )

            with st.container():
                with st.spinner("Starting camera + pose model..."):
                    # The processor overlays status text directly on the frame.
                    ctx = run_workout_webrtc(key="exercise")

                inject_webrtc_styles()

                # Live status indicator (from processor global metrics)
                metrics = None
                try:
                    from services.vision.exercise_video_processor import ExerciseVideoProcessor

                    metrics = ExerciseVideoProcessor.get_global_latest_metrics()
                except Exception:
                    metrics = None

                pose_detected = bool(metrics.get("pose_detected")) if isinstance(metrics, dict) else False
                reps = int(metrics.get("reps", 0)) if isinstance(metrics, dict) else 0

                status_text = "No Person Detected"
                status_color = "#FF4D4D"

                if isinstance(metrics, dict):
                    # Our processor sets pose_detected False for "No person" and "Low visibility".
                    # Use error hint to distinguish in the UI.
                    if pose_detected:
                        status_text = "Pose Detected"
                        status_color = "#2AF598"
                    else:
                        # If processor error mentions visibility, hint Low Visibility
                        err = str(metrics.get("error", "")).lower()
                        # If no explicit error, assume generic tracking issue
                        status_text = "Low Visibility" if "visibility" in err else "No Person Detected"
                        status_color = "#FFB020" if status_text == "Low Visibility" else "#FF4D4D"

                st.markdown(
                    f"""
                    <div style="
                      display:flex; justify-content:center; gap:10px; align-items:center;
                      margin-top:12px;
                      font-size:14px;
                      color: rgba(242,244,248,0.9);
                    ">
                      <span style="display:inline-block;width:10px;height:10px;border-radius:50%;
                        background:{status_color}; box-shadow:0 0 0 3px rgba(0,0,0,0.15);"></span>
                      <span style="font-weight:600;">{status_text}</span>
                      <span style="opacity:0.75;">• Reps: {reps}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


    st.divider()

    st.markdown("#### Workout History")

    user_id = st.session_state.get("user_id", 0)

    if isinstance(user_id, int):
        history_rows = get_users_exercises(user_id)

        arr = [
            {
                "Exercise": row['exercise_name'],
                "Reps": row['reps'],
                "Sets": row['sets'],
                "Time (sec)": row['time'],
                "Date": row['created_at'],
            }
            for row in history_rows
        ]

        df = pd.DataFrame(arr)

        if not df.empty:
            df["Date"] = pd.to_datetime(df["Date"]).dt.date
            agg_df = df.groupby(["Exercise", "Date"]).agg(
                {
                    "Reps": 'sum',
                    "Sets": "sum",
                    "Time (sec)": "sum",
                }
            ).reset_index()
            agg_df.index += 1
            st.dataframe(agg_df, use_container_width=True)
        else:
            st.info("No workout history found.")


if __name__ == "__main__":
    main()
