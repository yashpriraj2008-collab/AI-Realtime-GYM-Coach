# TODO: AI Real-time GYM Coach (Production Stabilization)

## Completed
- [x] PHASE 1: Stabilize MediaPipe Tasks + fix landmark extraction
- [x] PHASE 1: Add robust exception handling inside `recv()` with error overlay
- [x] PHASE 1: Add FPS throttling (~15 FPS), resize optimization, pose confidence gating
- [x] PHASE 1: Prevent duplicate rep counting after visibility gaps
- [x] Update requirements.txt to pinned stable versions
- [x] PHASE 5: Normalize detector output contract across detectors
- [x] PHASE 6: Performance/state stability (throttled voice checks)

- [x] PHASE 7: Centralized logger usage (Groq + voice pipeline init + processor errors)

## Next
- [ ] PHASE 8: Final cleanup
      - remove unused imports/files
      - ensure `main.py` wiring is reachable
      - verify build + run + basic endpoint/camera flow

## Verification (must run before finishing)
- [ ] `python -m py_compile ...` passes
- [ ] Streamlit app runs without blank screens
- [ ] WebRTC stream starts reliably and doesn’t freeze after a workout
- [ ] Metrics update correctly across set transitions
- [ ] UI text is readable on dark theme (sidebar + buttons + dashboard)
