# Optional FFmpeg and server-side audio preparation

Status: owner-approved initial deployment policy. Manual server preparation
only for now, not a new remote transcoding service or mandatory dependency.
Keep the native FFmpeg conversion code for optional local use.

## Evidence and scope

Upstream issue https://github.com/Thokoop/billy-b-assistant/issues/72 remains
open as reviewed December 6, 2026. Upstream main is pinned at
47a30169a542b4c8795c81ce7d588a5af4239d85. Native audio.py still averages the
main, vocal and drum stereo samples. The issue is source-dependent phase
cancellation; merely rewriting (L+R)/2 using the pan filter does not fix it.

The two confirmed executable use cases are song_manager.py (MP3/M4A and
nonconforming WAV upload normalization) and vision.py (USB webcam capture).
Prepared WAV and ZIP import, native playback, AI, Bluetooth, AEC and UAME
do not require the executable. Planned Sendspin PCM is also independent.
Keep CAMERA_HARDWARE=none if no camera is used. Raspberry Pi CSI camera
capture uses rpicam-still instead. A USB webcam requires local FFmpeg
unless a future alternative is implemented.

## Server preparation

Prepare full.wav, vocals.wav and optional drums.wav as stereo signed
16-bit PCM WAV at 24000 or 48000 Hz, consistently timed. Supply the normal
metadata.ini [SONG] section and positive bpm. Use the normal upstream
individual WAV or song-bundle upload mechanism. Preserve stems; FFmpeg
does not separate vocals/drums merely by converting formats.

Ordinary compatible mix:

    ffmpeg -i input.wav -map_metadata -1 -vn -c:a pcm_s16le -ac 2 -ar 24000 full.wav

For stereo content with confirmed cancellation, audition alternative
mono mixes on the server. For example, take the left channel and duplicate
it to both channels (do not upload mono WAV; upstream expects stereo):

    ffmpeg -i input.wav -map_metadata -1 -vn -af 'pan=stereo|c0=FL|c1=FL' -c:a pcm_s16le -ar 24000 full.wav

Or, for content specifically encoded in the stereo side component:

    ffmpeg -i input.wav -map_metadata -1 -vn -af 'pan=stereo|c0=0.5*FL-0.5*FR|c1=0.5*FL-0.5*FR' -c:a pcm_s16le -ar 24000 full.wav

Apply appropriate choice to each affected stem independently; listen and
verify levels before transfer. Do not blindly use side-only audio as a
general solution. Stereo averaging of duplicated channels preserves the
selected waveform. Existing mixed-only mode remains opt-in.

## Deployment and acceptance

Remove ffmpeg only from the mandatory system manifest and preflight
requirements, not from upstream code. Do not use the special Bookworm
Bluetooth optional-component migration mechanism to install a converter.
Local FFmpeg remains operator-installable; existing installations are
not automatically removed. The current native upload UI may report a
generic failure for nonconforming input without FFmpeg; prepare compatible
files on the server. USB webcam remains unavailable without local FFmpeg.
A clearer UI capability hint is a future refinement. No server-side job
API, upload automation or new service is implemented in this increment.

Verify clean ARM64 install without FFmpeg, native WAV and ZIP import,
native playback, mixed-only playback with UAME enabled, phase-sensitive
samples prepared off-device, and normal AI/BT/call behavior. A custom
audio-only or statically linked FFmpeg build is an alternative, not a
requirement. No physical tests or release activation performed here.
