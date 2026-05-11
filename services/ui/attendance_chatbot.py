import re
import streamlit as st
from typing import Any, Optional


WELCOME = "Hey! I’m your Gym Coach. Ask me about form, reps/sets, posture, workouts, or how to use the app."


def _safe_str(value: Any) -> str:
    if value is None:
        return ""
    try:
        s = str(value)
        return s
    except Exception:
        return ""


def _get_workout_context() -> dict[str, Any]:
    """
    Pull lightweight, workout-relevant state safely.
    Never raises. Never assumes keys exist.
    """
    state = st.session_state

    def g(key: str, default: Any = None) -> Any:
        try:
            return state.get(key, default)
        except Exception:
            return default

    exercise = g("exercise_type") or g("last_exercise_type") or "Workout"
    reps_per_set = g("reps_per_set", 0) or 0
    target_sets = g("target_sets", 0) or 0
    sets_completed = g("sets_completed", 0) or 0
    current_set_reps = g("current_set_reps", 0) or 0

    # Detector metrics are stored directly on session_state by the processor/detectors.
    def g_angle(key: str) -> Any:
        v = g(key)
        return v if v is not None else "N/A"

    context: dict[str, Any] = {
        "exercise": _safe_str(exercise),
        "reps_per_set": int(reps_per_set) if isinstance(reps_per_set, (int, float, str)) and str(reps_per_set).isdigit() else reps_per_set,
        "target_sets": int(target_sets) if isinstance(target_sets, (int, float, str)) and str(target_sets).isdigit() else target_sets,
        "sets_completed": int(sets_completed) if isinstance(sets_completed, (int, float, str)) and str(sets_completed).isdigit() else sets_completed,
        "current_set_reps": int(current_set_reps) if isinstance(current_set_reps, (int, float, str)) and str(current_set_reps).isdigit() else current_set_reps,
        "knee_angle": g_angle("knee_angle"),
        "back_angle": g_angle("back_angle"),
        "depth_status": _safe_str(g("depth_status")),
        "elbow_angle": g_angle("elbow_angle"),
        "body_alignment": _safe_str(g("body_alignment")),
        "hip_status": _safe_str(g("hip_status")),
        "shoulder_status": _safe_str(g("shoulder_status")),
        "swing_status": _safe_str(g("swing_status")),
        "extension_status": _safe_str(g("extension_status")),
        "back_arch_status": _safe_str(g("back_arch_status")),
        "front_knee_angle": g_angle("front_knee_angle"),
        "torso_angle": g_angle("torso_angle"),
        "balance_status": _safe_str(g("balance_status")),
    }
    return context


def _contains_any(q: str, phrases: list[str]) -> bool:
    ql = q.lower()
    return any(p in ql for p in phrases)


def _intent_for_question(q: str) -> str:
    q = q.strip().lower()

    if _contains_any(q, ["how do i", "how to", "tips", "form", "correct", "technique", "posture", "align"]):
        return "form_tips"
    if _contains_any(q, ["reps", "sets", "how many", "progress", "target", "how long"]):
        return "reps_sets"
    if _contains_any(q, ["help", "how to use", "usage", "what can you do", "app", "start workout", "buttons"]):
        return "app_help"
    if _contains_any(q, ["history", "workout history", "past", "previous", "records", "data", "df"]):
        return "history_help"
    if _contains_any(q, ["motivation", "push", "stay", "encourage", "keep going", "mental"]):
        return "motivation"
    if _contains_any(q, ["squat"]):
        return "exercise_squat"
    if _contains_any(q, ["push", "push-up", "pushup", "push-ups"]):
        return "exercise_pushup"
    if _contains_any(q, ["biceps", "curl", "dumbbell"]):
        return "exercise_curl"
    if _contains_any(q, ["shoulder", "press", "overhead"]):
        return "exercise_shoulder_press"
    if _contains_any(q, ["lunge"]):
        return "exercise_lunges"
    if _contains_any(q, ["progress", "show my workout", "status", "metrics", "rep", "set"]):
        return "workout_progress"

    # default: if user asks about an exercise name without other cues
    if any(ex in q for ex in ["squats", "push-ups", "biceps", "shoulder press", "lunges"]):
        return "form_tips"

    return "fallback"


def _fitness_reply(q: str) -> str:
    ctx = _get_workout_context()
    intent = _intent_for_question(q)

    exercise = ctx.get("exercise", "Workout")
    sets_completed = ctx.get("sets_completed", 0)
    target_sets = ctx.get("target_sets", 0)
    current_set_reps = ctx.get("current_set_reps", 0)
    reps_per_set = ctx.get("reps_per_set", 0)

    # Stable, short responses (no heavy AI)
    if intent == "app_help":
        return (
            "To use this app: choose an exercise/sets/reps in the sidebar → click **Start Workout** → keep your posture in-frame. "
            "I’ll guide you with form cues while reps count. When you’re done, click **End Workout**."
        )

    if intent == "workout_progress":
        if target_sets:
            return f"Current workout: **{exercise}** — Set {sets_completed}/{target_sets}, reps this set: {current_set_reps}/{reps_per_set}."
        return f"Current workout: **{exercise}** — reps this set: {current_set_reps}/{reps_per_set}."

    if intent == "history_help":
        return (
            "Workout history shows your recorded reps/sets/time aggregated by **exercise** and **date**. "
            "Use it to track improvement over sessions."
        )

    if intent == "motivation":
        return "You’ve got this. Focus on **controlled reps** and **clean form**—the workout works even if you go slower."

    if intent == "reps_sets":
        if target_sets and reps_per_set:
            return (
                f"Your plan: **{exercise}** — {target_sets} sets × {reps_per_set} reps. "
                "Aim for the same rep tempo each set; stop reps when form starts breaking."
            )
        return "For reps/sets: pick a range you can do with good form, then add reps slowly over time."

    # Exercise-specific form tips (based on context fields when available)
    if intent == "exercise_squat":
        depth_status = ctx.get("depth_status", "")
        knee_angle = ctx.get("knee_angle", "N/A")
        back_angle = ctx.get("back_angle", "N/A")
        depth_line = f"Depth: {depth_status}" if depth_status and depth_status != "N/A" else "Depth: aim for consistent depth (no bouncing)."
        return (
            "Squats — quick checklist:\n"
            f"- Keep knees tracking over toes (knee angle now: {knee_angle}).\n"
            f"- Maintain a stable torso (back angle now: {back_angle}).\n"
            f"- {depth_line}\n"
            "- Breathe: inhale on the way down, exhale as you stand."
        )

    if intent == "exercise_pushup":
        body_alignment = ctx.get("body_alignment", "")
        hip_status = ctx.get("hip_status", "")
        elbow_angle = ctx.get("elbow_angle", "N/A")
        align_line = f"Alignment: {body_alignment}." if body_alignment else "Alignment: keep a straight line (shoulders-hips-ankles)."
        hip_line = f"Hips: {hip_status}." if hip_status else "Hips: don’t sag or pike—move as one unit."
        return (
            "Push-ups — quick checklist:\n"
            f"- Keep your core tight and body rigid. {align_line}\n"
            f"- Control the lower: elbow angle now {elbow_angle}.\n"
            f"- {hip_line}\n"
            "- Wrist under shoulders, and press the floor away."
        )

    if intent == "exercise_curl":
        shoulder_status = ctx.get("shoulder_status", "")
        swing_status = ctx.get("swing_status", "")
        elbow_angle = ctx.get("elbow_angle", "N/A")
        shoulder_line = f"Shoulders: {shoulder_status}." if shoulder_status else "Shoulders: keep them down/back (no shrug)."
        swing_line = f"Swing: {swing_status}." if swing_status else "Swing: keep it controlled—no momentum."
        return (
            "Biceps curls — quick checklist:\n"
            f"- Curl with elbows staying close (elbow angle now: {elbow_angle}).\n"
            f"- {shoulder_line}\n"
            f"- {swing_line}\n"
            "- Slow on the way down; squeeze briefly at the top."
        )

    if intent == "exercise_shoulder_press":
        extension_status = ctx.get("extension_status", "")
        back_arch_status = ctx.get("back_arch_status", "")
        elbow_angle = ctx.get("elbow_angle", "N/A")
        return (
            "Shoulder press — quick checklist:\n"
            f"- Press overhead without over-arching (back arch: {back_arch_status}).\n"
            f"- Elbows: keep them stable (elbow angle now: {elbow_angle}).\n"
            f"- {('Extension: ' + extension_status + '.') if extension_status and extension_status != 'N/A' else 'Finish with full control at the top.'}\n"
            "- Exhale as you drive up; keep ribs down."
        )

    if intent == "exercise_lunges":
        balance_status = ctx.get("balance_status", "")
        front_knee_angle = ctx.get("front_knee_angle", "N/A")
        torso_angle = ctx.get("torso_angle", "N/A")
        return (
            "Lunges — quick checklist:\n"
            f"- Stable front knee (front knee angle now: {front_knee_angle}).\n"
            f"- Torso control (torso angle now: {torso_angle}).\n"
            f"- Balance: {balance_status or 'keep steady, don’t wobble at the bottom'}.\n"
            "- Step far enough to feel loaded but keep a tall posture."
        )

    # General form guidance based on selected exercise
    if intent == "form_tips":
        ex_lower = str(exercise).lower()
        if "squat" in ex_lower:
            return _fitness_reply("squat form tips")
        if "push" in ex_lower:
            return _fitness_reply("pushup form tips")
        if "biceps" in ex_lower or "curl" in ex_lower:
            return _fitness_reply("curl form tips")
        if "shoulder" in ex_lower:
            return _fitness_reply("shoulder press form tips")
        if "lunge" in ex_lower:
            return _fitness_reply("lunge form tips")
        return "Tell me the exercise (squat, push-up, curl, shoulder press, or lunges) and what feels wrong (depth, alignment, pain). I’ll guide you."

    # Fallback: generic coach response
    return (
        "I can help with workout guidance. Try asking:\n"
        "- “How do I do squats correctly?”\n"
        "- “How to improve push-up form?”\n"
        "- “How many reps/sets should I do?”\n"
        "- “How to use this app?”"
    )


def render_fitness_chatbot() -> None:
    """
    Floating bottom-right, collapsible, stable.
    This replaces attendance-style logic.
    """
    try:
        st.session_state.setdefault("fitness_chat_open", False)
        st.session_state.setdefault("fitness_chat_messages", [])

        if not st.session_state["fitness_chat_messages"]:
            st.session_state["fitness_chat_messages"] = [
                {"role": "assistant", "content": WELCOME},
            ]

        # Minimal CSS matching theme (no gradients/animations)
        st.markdown(
            """
            <style>
            .fitness-chat-toggle {
              position: fixed;
              right: 18px;
              bottom: 18px;
              z-index: 1000;
              border-radius: 0px;
              border: 1px solid rgba(249,250,251,0.25);
              background: #6366f1;
              color: #f9fafb;
              padding: 10px 14px;
              font-weight: 800;
              cursor: pointer;
              box-shadow: 0 10px 20px rgba(0,0,0,0.35);
              font-size: 13px;
            }
            .fitness-chat-panel {
              position: fixed;
              right: 18px;
              bottom: 64px;
              z-index: 1000;
              width: 320px;
              max-width: calc(100vw - 36px);
              border-radius: 0px;
              border: 1px solid rgba(249,250,251,0.18);
              background: #111827;
              padding: 10px;
              box-shadow: 0 10px 30px rgba(0,0,0,0.45);
            }
            .fitness-chat-messages {
              max-height: 240px;
              overflow: auto;
              padding: 4px 2px;
            }
            .fitness-msg {
              padding: 8px 9px;
              border: 1px solid rgba(249,250,251,0.12);
              margin: 7px 0;
              border-radius: 0px;
              background: rgba(17,24,39,0.9);
            }
            .fitness-msg-user {
              border-color: rgba(236,72,153,0.35);
              background: rgba(236,72,153,0.08);
            }
            .fitness-msg-assistant {
              border-color: rgba(99,102,241,0.35);
              background: rgba(99,102,241,0.08);
            }
            .fitness-chat-inputrow {
              display: flex;
              gap: 8px;
              margin-top: 8px;
            }
            </style>
            """,
            unsafe_allow_html=True,
        )

        btn_label = "Coach ✓" if st.session_state["fitness_chat_open"] else "Coach Chat"
        if st.button(btn_label, key="fitness_chat_toggle", help="", use_container_width=False):
            st.session_state["fitness_chat_open"] = not st.session_state["fitness_chat_open"]

        if not st.session_state["fitness_chat_open"]:
            return

        st.markdown('<div class="fitness-chat-panel">', unsafe_allow_html=True)

        st.markdown('<div class="fitness-chat-messages">', unsafe_allow_html=True)
        for msg in st.session_state["fitness_chat_messages"][-30:]:
            role = msg.get("role")
            content = msg.get("content", "")
            css = "fitness-msg-user" if role == "user" else "fitness-msg-assistant"
            safe_content = content if isinstance(content, str) else str(content)

            st.markdown(
                f'<div class="fitness-msg {css}"><div style="font-weight:800;margin-bottom:4px;">{"You" if role=="user" else "CoachBot"}</div><div style="color:#f9fafb;white-space:pre-wrap;">{safe_content}</div></div>',
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

        with st.form("fitness_chat_form", clear_on_submit=True):
            user_text = st.text_input(
                "Ask",
                value="",
                key="fitness_chat_input_local",
                placeholder="e.g., How do I do squats correctly?",
                label_visibility="collapsed",
            )
            submitted = st.form_submit_button("Send", use_container_width=True)

            if submitted:
                q = (user_text or "").strip()
                if q:
                    st.session_state["fitness_chat_messages"].append({"role": "user", "content": q})
                    reply = _fitness_reply(q)
                    st.session_state["fitness_chat_messages"].append({"role": "assistant", "content": reply})
                    st.rerun()

        st.markdown("</div>", unsafe_allow_html=True)

    except Exception:
        # Must never crash the app.
        return


# Backward-compatible name used by main.py
def render_attendance_chatbot() -> None:
    render_fitness_chatbot()
