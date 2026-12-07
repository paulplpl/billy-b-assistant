# ALSA hardware acceptance

Use the native ALSA/PortAudio path. No custom asound.conf, modification of
/usr/share/alsa/alsa.conf, ALSA loopback, MPD/MPC, or custom mixing is
required for the USB-audio baseline. Do not remove existing configuration
from other devices without verifying their audio and preserving backups.
HDMI cards can remain present. Use the native Billy audio settings to
select actual devices; prefer stable USB paths. Do not enable I2S overlays
for USB-only audio; check GPIO conflicts on other hardware.

## Operator procedure

Install alsa-utils if absent. From the checkout, as the service user:

    python3 tools/alsa_test.py --list

Select card IDs from the playback and capture listings. For the tested
USB combination, the example invocation is:

    python3 tools/alsa_test.py --speaker UACDemoV10 --mic Audio

The test lists devices and reads the speaker mixer controls, requests
operator confirmation before playback or recording, plays a 48 kHz stereo
S16_LE test tone, records five seconds of 48 kHz mono S16_LE through
plughw, and replays the recording. Start with safe speaker volume and stop
competing audio applications beforehand. No automatic mixer changes.
The recording is temporary, local and normally deleted on exit. Never
run the physical test in CI; CI mocks subprocesses.

A pass is an operator-confirmed basic ALSA test, not proof of direct
PortAudio stream compatibility, wake-word channel handling, AEC, motor
behavior or Bluetooth coexistence. ALSA plug conversion can hide native
format limitations; verify the actual native devices during Billy startup.

## Mixer calibration

Use alsamixer -c <speaker-card-ID> to adjust the hardware playback level.
Record the actual control name/value with amixer -c <speaker-card-ID> scontents.
Do not generalize a device's mixer level to other installations or hard-code
it in the application. The separate Billy PLAYBACK_VOLUME still applies.
If desired, save the current ALSA mixer state with sudo alsactl store and
verify that it restores after reboot. Do not save a global hardware default
in Git; only document non-secret calibration evidence.

## Initial owner-reported USB bench test (December 6, 2026)

Basic ALSA enumeration, tone, microphone record and recording playback all
passed using the preceding manual commands, without custom /etc/asound.conf
or ~/.asoundrc and without loaded snd_aloop. USB speaker UACDemoV10 and
capture card Audio (AB13X USB Audio). HDMI playback devices remain present.
Playback was initially quiet; owner adjusted alsamixer to 86 (exact control
name/units and persistence not yet confirmed). No new script was run on
the device for this evidence; this script reproduces that manual procedure.
Mixer restore after reboot remains pending.

## Native application and speech calibration (December 6, 2026)
Owner-reported foreground test of application commit
08a7265454a41ebd06c28ee7bcbc0aff4670c984 using the prepared Python 3.13
locked environment. PortAudio enumerated the USB speaker (2 output
channels) and AB13X USB Audio (1 input, 2 output channels). Explicit
USB-path preferences selected the intended devices, independent of the
system-wide PortAudio default. Core startup opened the native capture and
playback streams, captured at 48000 Hz and resampled to 24000 Hz. Button
trigger and wake-up playback worked. Motors remained disabled.

Initial local silence threshold 2000 rejected candidate speech turns:
reported peak RMS 1016.8, 1206.7 and 1921.6; one idle/timeout RMS sample
33.7. Server-side speech events did occur, but local filtering rejected
the turns. Owner reported comfortable speech detection after setting
SILENCE_THRESHOLD=500 locally. Treat this as initial per-device calibration,
not a universal default or proof of all B04 conversation lifecycle checks.
No change to upstream filtering, ALSA routing or global device defaults.
For device-side deployment, validate hardware mixer gain, ambient RMS,
normal speech RMS, clipping and end-to-end turn acceptance. Preserve
calibrated gain and silence threshold through updates. Full quantitative
calibration, AEC, wake-word, Bluetooth coexistence and reboot persistence
remain unverified. No private device configuration or recordings committed.
