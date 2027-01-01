# Spatial audio

Head-tracked spatial audio on Linux, like Apple's spatial audio on an iPhone: MousePods adds an
output called **MousePods Spatial**. Anything you play through it (Spotify, YouTube, games, films)
is rendered in 3D in your AirPods, and the sound stays in place in the room while you turn your
head: stereo sounds like two speakers on your desk, 5.1 / 7.1 comes from all around.

## Use it

1. Overview page: switch **Spatial audio** on. The first time, MousePods downloads the HRTF
   (1.1 MB, see below). "MousePods Spatial" becomes the default output; your previous output comes
   back when you switch it off.
2. Click **Play a test sound**: a chime walks around your head (front, right, back, left). Turn
   your head while it plays: it stays where it is in the room.
3. Play anything. If something was already playing, pause and play again so it moves to the new
   output.
4. Look straight at your screen and press **Recenter** (or Ctrl+Alt+C).

Settings, Spatial audio:

| Setting | What it does |
|---|---|
| Intensity | 0 = plain stereo, 1 = full 3D. Around 0.5 to 0.75 keeps music clear and still spatial. Changes live |
| Head tracking | Off: the sound turns with your head, like normal headphones |
| Width | Angle of the front speakers |
| Use it as the default output | Switch the default output automatically |

## Good things to try

- **Browser games**: [Krunker.io](https://krunker.io) or [Shell Shockers](https://shellshock.io):
  steps and shots stay anchored to the screen when you turn your head.
- **Music and videos** (Spotify, YouTube): two virtual speakers in front of you.
- **Real surround**: a Steam game through Proton (it outputs 7.1 when the output is 7.1, which
  MousePods Spatial is) or a 5.1 film in VLC or mpv: sounds really come from behind and the sides.
- **Binaural recordings and "8D audio"** are already 3D: set the intensity to 0 for those.

Most things in a browser are stereo, so you get the two front speakers there; surround needs a
5.1 / 7.1 source.

## With a speaker (JBL Flip...)

Connect a Bluetooth speaker to the computer as well as the AirPods, put it in front of you and turn
on **Settings → Speaker + AirPods → Play with a speaker**. The speaker plays the centre of the
image and the bass (mid + centre + LFE, mono); the AirPods play what a mono speaker cannot: the
stereo width (the side, L − R, which with the speaker's mid rebuilds left and right), the
surround, and a little of the centre. The AirPods part stays anchored to the room, so the whole
sound stays around the speaker when you turn your head. Open AirPods (AirPods 3) let the speaker
through; with AirPods Pro use transparency mode.

1. Look at the speaker and press **I'm looking at the speaker** (it recenters the head).
2. Press **Play clicks**: the same click on both. Move **Speaker delay** until you hear one click,
   not two (more when the speaker is heard later, negative when the AirPods are).
3. Balance with **Speaker level**, **Centre in the AirPods** and **Surround**.

Stereo music gets a rear ambience made from the side (delayed 12 ms, darker, opposite polarity on
the two rear speakers); 5.1 / 7.1 sources keep their real surround channels. The speaker is found
by its name ("JBL..."), else it is another Bluetooth output that is not AirPods
(`speaker_sink` in the config picks one by node name). Without a speaker, everything goes to the
AirPods as usual. The volume of the speaker is left as it is; the AirPods are put at 100 % and
the "MousePods Spatial" slider sets the level of both (`full_output_volume`).

**One Bluetooth adapter may not carry both.** Two music (A2DP) links at once is allowed by the
spec, but some adapters refuse the second one: on an Intel AX211 laptop the speaker and the AirPods
each worked alone, and whichever connected second failed (`br-connection-create-socket`), or the
AirPods fell back to their call profile (mono, 16 kHz). MousePods then plays everything in the
AirPods, since a side-only feed cancels out in mono. A USB Bluetooth dongle for the speaker, or the
speaker on a cable (the JBL Flip 7 plays audio over USB-C, found by its name too), avoids this.

What it cannot do: know where you are in the room. The AirPods give the head's orientation, not
its position, and Bluetooth signal strength is far too noisy for a distance.

## How it works

- A virtual 7.1 sink (PipeWire null sink) receives the sound; `pw-record` reads it block by block
  (512 frames at 48 kHz) and `pw-play` sends the result to the AirPods.
- Every block, each speaker's direction relative to the head is computed from the head angles,
  and the HRIR for that exact direction comes from libmysofa (interpolated, not a fixed grid).
- The block is convolved with the new HRIR and with the previous one, and the two are crossfaded:
  turning the head never clicks.
- Diffuse-field equalisation keeps the timbre close to the original; a limiter prevents clipping.
- Extra latency: about 30 to 50 ms. CPU: a few percent of one core for stereo.

Code: `spatial_audio.py` (sink, streams, control) and `spatial_render.py` (the DSP).

## HRTF

MousePods uses the **MIT KEMAR** dummy-head measurements by Bill Gardner and Keith Martin (MIT
Media Lab), in the SOFA format from the [SOFA conventions database](https://sofacoustics.org/data/database/mit/).
The file is not shipped with MousePods: it is downloaded on first use from sofacoustics.org and
checked against a fixed SHA-256 (`hrtf_download.py`). Any other `.sofa` file placed in the
`hrtf` folder of MousePods' data folder can be used instead.

## Requirements

PipeWire (with `pw-cli`, `pw-record`, `pw-play`, `pw-dump`), libmysofa and numpy. The Flatpak has
them all; it needs access to PipeWire and to the sound server for this
(`--filesystem=xdg-run/pipewire-0`, `--socket=pulseaudio`).
