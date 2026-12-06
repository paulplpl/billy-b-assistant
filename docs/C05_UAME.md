# C05 — Universal Audio Motion Engine, initial increment

Implemented on integration branch: pure mono int16 analysis at 24/48 kHz;
stateful 300–3400 Hz voice band, Hann FFT (42.7 ms, 50% overlap), 40–120 Hz
onsets for tail, 120–300 Hz sustained accents for head. Provisional thresholds
and refractory intervals (0.35 s tail, 3 s head). Hardware requests go through
native motor locks, motion tokens and stop scheduler; no direct GPIO access.
Head/tail pulses are mutually exclusive, bounded to 0.35/0.12 s; existing
scripted head/tail moves take precedence. Enable only with
MIXED_AUDIO_VISUALIZER_ENABLED=true. Bluetooth calls and disabled-mode paths
retain native mouth animation. Full-only local WAV playback is opt-in; normal
stem playback unchanged. Hybrid stem/mixed animation and UI/editor eligibility
review remain future work. No new ALSA device, loopback or capture process.

Limitations: mixed-only files use the existing upstream 24/48 kHz stereo WAV
contract. DSP thresholds and motion durations are uncalibrated; frequency bands
do not isolate vocals. Bluetooth teardown invalidates session motion; queued
audio ownership and interruption behavior, underruns, physical duty and thermal
limits must be tested. No physical tests performed. No network player is enabled
by this increment. See ADR-014/015 for accepted architecture.
