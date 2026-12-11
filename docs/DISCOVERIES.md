# New findings: AirPods (3rd generation) motion sensors over AACP

**Head tracking and raw IMU data from AirPods 3 (A2564 / A2565, Bluetooth product ID `0x2013`) on a non-Apple host, through Apple's RemoteHID protocol (HID over AACP).**

Author: Matteo Gaudioso ([@starman-tech](https://github.com/starman-tech)) · reverse-engineered with the help of Claude (Anthropic) · first published November 2026 · licensed [CC BY 4.0](LICENSE-CC-BY-4.0.txt) (credit required).
Tested on: AirPods 3, firmware marketing version `6296592`, Ubuntu 24.04, BlueZ 5.72, Python 3.12.

> **Scope of the "new" claim.** On 4 November 2026 we searched LibrePods (code, docs, issues and PRs), the
> pabloaul/apple-wireshark dissector, mutix, ntpods, librepods-rs, pods-head-tracker, airpods-head-track (both forks),
> aap-head-tracker, MagicPods, GitHub code search and the general web. None of them documented any of the items marked
> **NEW** below. Each such project lists AirPods 3 as "untested", "expected" or "not supported" for head tracking.
> If you know of earlier work, please open an issue, and we will credit it.

---

## Summary

| # | Finding | Status | New? |
|---|---|---|---|
| 1 | AirPods 3 stream head-tracking / IMU data to a Linux PC | ✅ verified on hardware | **NEW** |
| 2 | AirPods 3 **ignore** the SensorDataWX protocol used by AirPods Pro 2/3/4 and AirPods 4; they use the legacy RTBuddy `0x800` channel | ✅ verified | **NEW** |
| 3 | The `0x800` channel carries **Apple RemoteHID** (HID over AACP), with a complete wire format | ✅ verified (format taken from iOS pseudocode, cross-checked against clone firmware and hardware) | **NEW** (first public write-up) |
| 4 | Start sequence: **HostConnect → DeviceConnect → SetReport(feature 1 = report interval in µs)** | ✅ verified | **NEW** |
| 5 | The AirPods 3 sensor catalog: 8 HID devices with fixed IDs, and their decoded report descriptors | ✅ verified | **NEW** |
| 6 | The L2CAP **receive MTU hides every motion sensor** at the Linux default (672) | ✅ verified | **NEW for AirPods 3** (seen before only for heart rate on AirPods Pro 3, by ntpods) |
| 7 | Sample rate set in µs; up to **~210 Hz** (vs 25 Hz in public head trackers) | ✅ measured | **NEW** |
| 8 | Raw `accel` / `gyro` HID sensors (int32, 10⁻⁵ units) next to the fused `devmotion6` stream | ✅ verified | **NEW** |
| 9 | Units of the 58-byte motion block: gyro ≈ 0.122 °/s per LSB, gravity and user acceleration ≈ 1000 per g | ✅ measured | Partly new (layout was known, the scales were not) |
| 10 | Power behaviour: sensors **off in the case**, fused stream **frozen** when a bud lies still out of the ear, streams **cancelled** when the primary bud changes, proximity flapping when a bud is held | ✅ observed | **NEW** |
| 11 | The "per-connection service ID" of the `0x800` announcements is a **generation counter**, and the "constant bytes" are the sub-packet header | ✅ verified | **NEW** (corrects an open question in the dissector) |
| 12 | The 58-byte motion block carries the earbuds' **own motion state** (still / fidget / moving), a motion energy, a sample counter and the earbuds' clock | ✅ verified on labelled recordings | **NEW** |
| 14 | When the primary bud changes, the head motion moves to **the other bud, whose sensor axes are mirrored** (gravity X flips sign); the re-announced services carry each bud's side (`LocationID`), serial, factory configuration and a per-bud `PRXC` table | ✅ observed (one session) | **NEW** |
| 15 | macOS lists every RemoteHID service of connected AirPods (name and full report descriptor) in the IORegistry, so a model's sensor catalog can be read on any Mac; **AirPods Max (USB-C)** expose the same `devmotion6` / `accel` / `gyro` / `cma` as AirPods 3, plus a new `B2PRelayHIDDevice` | ✅ observed (one headset, macOS only) | not searched yet |

---

## 1. AirPods 3 motion data on a non-Apple host

With the sequence in §4, AirPods 3 send fused head-tracking samples (attitude quaternion, rotation rate, user
acceleration, gravity) to a plain Linux PC over BR/EDR. No root, no Apple device, no kernel driver.

- Evidence: `captures/airpods3_motion_capture.json` (4 187 samples recorded while turning the head left/right, up/down
  and tilting it), and `captures/airpods3_glide_raw2.json` (raw RemoteHID frames, including the `accel` and `gyro` streams).
- Used in practice: `airpods_mouse_controller.py` turns the stream into a mouse / pointer.

## 2. AirPods 3 do not speak SensorDataWX

Every published head-tracking tool starts the stream with a SensorDataWX command (RTBuddy descriptor `0x00100000`,
protobuf `ServiceSetting{service, 2, 01 + u32 interval}`), on service 14 (ACTIVITY) or 16 (DEVMOTION6).

AirPods 3 **never answer** any of these: no data, and not even the `idk_start_ack` (field 9) that newer AirPods send.
We tried service IDs 1–31, 79 and 82, `two` = 0/1/2, both known start packets, the "14 then 16" order, `request_all_descriptors`,
handshake minor version 3, the `0x29` country code, the `09 00 06 01` connection takeover, and an Apple PnP DeviceID with a
re-pair. Their capabilities reply (opcode `0x02`) lists `0x40` (spatial audio) but **not `0xE0`** ("sensor data v2").

## 3. The `0x800` channel is Apple RemoteHID (HID over AACP)

AirPods 3 announce their sensors on the legacy RTBuddy **Sensor** channel (descriptor `0x00000800`). This channel carries
Apple's **RemoteHID** protocol, implemented on iOS in `RemoteHID.framework` (`HIDRemoteDeviceAACPServer`). Each sensor is a
virtual HID device: it publishes a HID report descriptor and is driven with HID Get/SetReport.

The full wire format is in [REMOTEHID-PROTOCOL.md](REMOTEHID-PROTOCOL.md). In short:

```
04 00 04 00 17 00 | 00 08 00 00 | len u16 LE | 00 gen 00 side*2 | sub-packet | sub-packet | …
sub-packet = u32 LE header: bits 0-6 deviceID · 7-16 length (incl. header) · 17-19 kind · 20 timestamp · 21 response · 22 status
kind: 0 Connect · 1 Disconnect · 2 InputReport · 3 SetReport · 4 GetReport · 5 DeviceConfirmConnect
```

Sources and cross-checks:
- iOS 26.1 `RemoteHID.framework` pseudocode (the public restore dump `EthanArbuckle/iPhone18-3_26.1_23B85_Restore`): encoders and the `endpointPacketHandler` switch.
- Static disassembly of a third-party AirPods-clone firmware (`spacedouut/OpenHuilian`, `FUN_00ca78b4`). It expects exactly `08 05 06 00 | 02 | 04 01 00 00 00`, which decodes as **SetReport(device 8, feature, report 4 = 1)** with the same header layout.
- Real AirPods 3: every announcement and every reply matches the format (see the tests in `tests/test_engine.py::TestProtocol`).

## 4. Starting the motion stream on AirPods 3

1. Open L2CAP PSM `0x1001` with `BT_SECURITY_MEDIUM` and **receive MTU 2582** (see §6).
2. Standard AAP handshake, `0x4D` features, `0x0F` notifications.
3. **HostConnect**: `04 00 04 00 17 00 00 08 00 00 08 00 | 00 gg 00 00 | 00 02 00 00`
4. The buds answer with one **DeviceConnect** per sensor (plist + HID report descriptor). Note the deviceID of `devmotion6`.
5. **SetReport, feature report 1 (Report Interval, µs)** on `devmotion6` (device 7):
   `04 00 04 00 17 00 00 08 00 00 0e 00 | 00 gg 00 00 | 07 05 06 00 | 02 | 01 10 27 00 00` (10 000 µs)
6. **InputReport** frames arrive (kind 2, device 7, 59 bytes): a `00` report-type byte, then the **same 58-byte block** as SensorDataWX.
7. Stop: the same SetReport with interval 0.

## 5. AirPods 3 sensor catalog

| ID | Service | Kind | Notable reports |
|---|---|---|---|
| 1 | `kadabra` | vendor | input reports 1, 2, 4… (unknown) |
| 2 | `mando` | vendor | 8 input reports (unknown) |
| 3 | `neorelay` | vendor | 11 input reports (unknown) |
| 4 | `accel` | **HID Sensor accelerometer 3D** (usage 0x73) | input: X/Y/Z int32, unit exponent −5, + timestamp |
| 5 | `gyro` | **HID Sensor gyrometer 3D** (usage 0x7A) | input: X/Y/Z int32, unit exponent −5, + timestamp |
| 6 | `cma` | CoreMotion activity | input 1 (1456 bits) |
| 7 | **`devmotion6`** | fused motion | input 1: u64 timestamp + 182-byte vendor block |
| 8 | `iedrelay` | vendor | input 2 (166 bytes) |

All of the sensor devices (4, 5, 6 and 7) share the same feature reports: **1 = Report Interval** (HID Sensor 0x030E, u32 µs),
2 = Report Latency (0x031B), 3 = vendor `0xFF15:1`, 4 = Max FIFO Events (0x031A).
The decoded descriptors are in [AIRPODS3-SENSORS.md](AIRPODS3-SENSORS.md).

## 6. The MTU hides the sensors

With the Linux default L2CAP receive MTU (**672**), AirPods 3 announce only `iedrelay` (649 B), `neorelay` (633 B) and
`mando` (590 B), every descriptor that fits. With `imtu = 2582` (the value iOS uses), they also announce `cma` (723),
**`devmotion6` (833)**, `gyro` (819), `accel` (820) and `kadabra` (892). The motion sensors are simply invisible at the default MTU,
and this is probably why AirPods 3 looked unsupported.

## 7. Sample rate

| Feature 1 value (µs) | Measured rate |
|---|---|
| 40 000 | ~25 Hz (expected) |
| 20 000 | ~57 Hz |
| 10 000 | ~110 Hz |
| ≤ 5 000 | ~210 Hz (floor, about 5 ms) |

At ~180 Hz, the link showed 12 gaps over 50 ms in 23 s (shared with A2DP and a BLE mouse), so 100 Hz is a good default.

## 8. Raw accelerometer and gyrometer

`accel` (device 4) and `gyro` (device 5) are standard HID Sensor devices, started the same way (SetReport feature 1). The input
report is: `01` (report ID), X, Y, Z as int32 LE (unit exponent −5, so **accel in 10⁻⁵ g**: about 100 000 at rest), then
a timestamp and status bits. They kept streaming at ~100 Hz in cases where `devmotion6` was frozen.

## 9. Units of the 58-byte motion block

Known layout (LibrePods PR #887, mutix): `[0]=01`, `[1:9]` u64 ns timestamp, `[20:26]` attitude, `[26:32]` rotation rate,
`[38:44]` user acceleration, `[44:50]` gravity. Measured on AirPods 3:

- `[20:26]`: vector part of a unit quaternion, Q15 (w = √(1−|v|²)); world frame with Z vertical (gravity rotates to ≈ (0, 0, −0.98)).
- `[26:32]`: **≈ 0.122 °/s per LSB** (consistent with a ±4000 °/s IMU), from integrating it against the quaternion.
- `[44:50]`: ≈ **1000 per g** (|g| = 981–1000 at rest).
- `[38:44]`: user acceleration with gravity removed, same scale; noise ≈ 0.02–0.03 g at rest.

## 10. Power and state behaviour (AirPods 3)

- **In the case, the sensors are off.** There is no DeviceConnect at all, even after HostConnect and a full Bluetooth reconnect. Taking one bud out brings the 8 devices back within seconds.
- **A bud lying still out of the ear freezes `devmotion6`.** The rotation rate stays exactly 0 for seconds, and the next gentle motion can be missed.
- **When the primary bud changes** (a bud goes in or out of the case), the AACP link is reset by the buds, or all sensors are re-announced. Running streams are cancelled and must be re-armed.
- **Ear detection flaps** between "in ear" and "out of ear" when a bud is held in the fingers (proximity sensor).
- After many sessions in a row, the buds can **stop announcing** sensors. A Bluetooth `disconnect` + `connect` fixes it.

## 11. Corrections to open questions

pabloaul/apple-wireshark parses the `0x800` body as "2 unknown, 4 unknown, 2 unknown, plist". The real layout is:
`00 | generation | 00 | side*2`, then the **sub-packet header u32** (for example `87 98 01 00` = device 7, length 817, kind 0 = DeviceConnect), then the plist.
The byte that "changes on every connection" is the generation counter. The two "constant" bytes belong to the header (they encode the deviceID and the length).

---

## 12. Inside the 58-byte block: the earbuds' own motion state

Public decoders read the quaternion, gyro, user acceleration and gravity of the 58-byte block and
skip the rest. Correlating the other bytes with our labelled recordings (`captures/gestures_labeled.json`:
silence, talking, chewing, teeth clicks, nods, shakes, tilts; `captures/cma_walk.json`: sitting,
standing, walking, jogging) gives this layout (AirPods 3, devmotion6 at ~45 Hz):

| Bytes | Type | Meaning | Evidence |
|---|---|---|---|
| 0 | u8 | always 1 | constant |
| 1–8 | u64 | timestamp, ns | known |
| 9 | u8 | always 3 | constant |
| 10 | u8 | flag, 0 or 4 | 4 is more frequent when still; meaning not isolated |
| **11** | u8 | **motion state computed by the earbuds**: `0x43` still, `0x83` small motion, `0x03` moving | silence 0x43 ≈ 78 %; talking / chewing 0x83 > 80 %; walking 0x03 75 %, jogging 0x03 90 %; standing 0x43 55 % |
| 12–15 | u32 | **earbuds' clock**, ~0.9 MHz | +19 870 ticks per block, linear |
| 16–19 | — | zero | constant |
| 20–25 | 3 × int16 | attitude, Q15 vector part | known |
| 26–31 | 3 × int16 | gyro, ~0.122 °/s per LSB | known (§9) |
| 32–37 | 3 × int16 | one value repeated three times, rising **linearly** by ~2.15 per second | correlation with time 1.00 in every recording; a slow clock or counter, not a temperature |
| 38–43 | 3 × int16 | user acceleration, ~1000 per g | known (§9) |
| 44–49 | 3 × int16 | gravity, ~1000 per g | known (§9) |
| **50–53** | float32 | **motion energy**: ~1e-5 at rest, ~1.7e-4 talking / chewing, ~1e-3 shaking, ~6e-2 walking | log-correlation with the gyro rate 0.77–0.80 |
| **54–55** | u16 | **sample counter**, +4 per block, wraps at 65 536 | the IMU runs 4× faster than the fused stream; a bigger jump means lost samples |
| 56–57 | — | zero | constant |

The motion state is presumably what Apple's spatial audio uses to tell "head still at the desk"
from "walking around". MousePods decodes it in `parse_meta()` and shows it as `activity` in the live
telemetry (`tests/test_motion_meta.py` checks it against the recordings). The same 58-byte block is
used by AirPods Pro over SensorDataWX, so the fields are probably there too (not checked yet).

## 13. What Apple's public HID code says about the unknown services

No public source names `kadabra`, `mando`, `neorelay` or `iedrelay` (web, code search and iOS
binary string diffs checked, November 2026). Apple's open-source HID code still explains part of the
descriptors:

- In Apple's HID usage tables, page `0xFF00` usage `0x23` is a vendor **Message** collection and
  `0x25` a vendor **Payload** ([AppleHIDUsageTables.h](https://raw.githubusercontent.com/acidanthera/MacKernelSDK/master/Headers/IOKit/hid/AppleHIDUsageTables.h)).
  So `kadabra` (`0xFF00:0x23`) is a message whose 64-bit field is probably a Bluetooth remote timestamp,
  and `iedrelay` (`0xFF00:0x25`) carries an opaque payload. Page `0xFF0C` is Apple's motion page
  (Activity, DeviceMotion6…), page `0xFF0A` heart rate.
- Apple's `HIDSensorTimeFilter` and `HIDSensorControlFilter` match `Transport = "BT-AACP"`, i.e.
  exactly these RemoteHID services, and map their 64-bit remote timestamps to host time
  ([IOHIDFamily plug-ins](https://github.com/apple-oss-distributions/IOHIDFamily/tree/main/IOHIDEventSystemPlugIns)).
- iOS 26's `heartratecoordinatord` logs "AACP HR … conf … loc … gen": **AirPods Pro 3 heart rate travels
  over the same RemoteHID channel** ([ipsw-diffs](https://github.com/blacktop/ipsw-diffs/blob/main/iOS/26_0_23A5336a__vs_26_0_23A340/MACHOS/heartratecoordinatord.md)).
- CoreMotion's headphone activity states are static, pedestrian, walking, running and "other moving"
  ([ipsw-diffs, iOS 18.4](https://github.com/blacktop/ipsw-diffs/blob/main/iOS/18_3_1_22D72__vs_18_4_22E5200s/DYLIBS/CoreMotion.md));
  the public `CMHeadphoneActivityManager` delivers `CMMotionActivity` (stationary / walking / running…,
  confidence 0–2). The motion state of §12 and the `cma` service are probably the earbud side of this.
  Apple lists AirPods Pro 2 and AirPods 4 for that API, not AirPods 3.

Inferences, not verified: `iedrelay` = in-ear detection data; `mando` / `neorelay` = fragmented relay
channels (between buds or for diagnostics).

## 14. What a primary-bud switch shows (AirPods 3, November 2026)

Guided recording, one earbud taken out then put back, each side in turn. When the bud that streams
the motion leaves the ear, the AirPods send, within 30 ms:

| Message | Content | Source of the name |
|---|---|---|
| AAP `0x06` | ear state (known) | LibrePods |
| AAP `0x08` | **bud role**: byte 6 = `01` left primary, `02` right primary | LibrePods, `android/rewrite` branch |
| AAP `0x04` | battery (known) | LibrePods |
| AAP `0x0C` | a Bluetooth address (stored reversed) + 2 bytes; one per switch, plus the host's | LibrePods (`MAC_ADDRESS` / `TIPI_3`) |
| AAP `0x0E` | **audio source**: address + type (`00` none, `01` call, `02` media) | LibrePods |
| AAP `0x2E` | **connected devices**: count, then address + 2 unknown bytes per device | LibrePods |
| RemoteHID kind 0 ×8 | every service re-announced (DeviceConnect plists) | this document |

The re-announced plists carry fields that the first announcement already had but that only make sense
across a switch:

- `LocationID` changes: **1 = right bud, 2 = left bud** (matched with the `0x08` role in the same burst).
- The sensor services (`accel`, `gyro`, `cma`, `devmotion6`) carry each bud's own **`SerialNumber`** and
  **`CFG#`** (Apple's SysCfg "configuration number", e.g. `X2055/MP/…/*/*`).
- `kadabra` and `iedrelay` carry **`PRXC`**, 74 bytes that differ between the two buds: a header and ten
  6-byte entries, keyed by 20000, 23000, 28000, 30000 and 36000 (twice) with a measured value each.
  Apple's SysCfg has a `PxCl` key named "Proximity Calibration"; `PRXC` is probably the in-ear
  proximity sensor's factory calibration. Not verified.

**The two buds' sensors are mirrored.** With the head still, the fused gravity of `devmotion6` reads
about (−0.35, −0.89, −0.35) g on the right bud and (+0.33, −0.91, −0.31) g on the left one: X flips,
Y and Z stay. The raw `accel` service shows the same. A head calibration made on one bud is
therefore not valid on the other one. Yaw (rotation about gravity) is unaffected; the pitch and roll
axes are. Every recording in `captures/` before this one was made on the right bud.

The gyro bias of the two buds differs by less than 0.5 °/s: the automatic bias tracking copes with
it. MousePods shows the bud that streams the motion, the role, the audio source, the number of
connected devices, both buds' masked serials and the link quality on the Labo page. It never keeps
the addresses.

Sent on press only, not seen here: stem presses (AAP `0x19`) arrive only after
`09 00 39 0F` and give the **type** of press (single, double, triple, long). No message seen so far
carries a press force.

## 15. Reading a model's RemoteHID catalog from a Mac; AirPods Max (USB-C) (November 2026)

Contributed by [lefotugrapher](https://github.com/lefotugrapher) ([issue #12](https://github.com/starman-tech/mousepods/issues/12)).
Tested on: AirPods Max (USB-C), product ID `0x201F`, firmware `7E108`, macOS 26.5.2 on an Apple M3 Pro. Not tested on Linux.

**The catalog of §5 can be read on a Mac, without a capture.** macOS turns each RemoteHID service of connected AirPods into an
`IOHIDUserDevice` (and opens the motion ones itself, `DeviceOpenedByEventSystem`) with
`Transport = "BT-AACP"` and `HIDVirtualDevice = true`, the service name in `AccessoryService` and the complete
report descriptor in `ReportDescriptor`. This is the transport Apple's sensor filters match (§13). So:

```bash
ioreg -a -r -c IOHIDUserDevice -l -w0 > hid.plist   # then keep the entries whose Transport is BT-AACP
```

should give the service list of any model a Mac connects (checked here on one model), with no Linux host, no MTU change and no pairing changes.
Remove `SerialNumber` and `BT_ADDR` before sharing. What macOS does not show: the RemoteHID device numbers
and the DeviceConnect plists themselves.

**AirPods Max (USB-C).** Five services ([catalog](AIRPODSMAX-SENSORS.md), raw data in
[`captures/airpodsmax_usbc_remotehid_ioreg.json`](../captures/airpodsmax_usbc_remotehid_ioreg.json)):

- `devmotion6`, `accel`, `gyro` and `cma`, with report descriptors **byte-identical** to the AirPods 3 ones.
- `B2PRelayHIDDevice`, new: vendor page `0xFFCC`, input reports 2 to 14 of 32 to 224 bytes, no feature report.
- No `kadabra`, `mando`, `neorelay` or `iedrelay`. All five services share one `LocationID`.

On the same Mac, CoreMotion's `CMHeadphoneMotionManager` delivered 1003 samples in 20.0 s (50 Hz, every interval
20 ms, sensor location left) while the head turned, nodded and tilted. 50 Hz is what CoreMotion gives apps; it says
nothing about the rate `devmotion6` gives when MousePods asks for 10 000 µs.

**What it means for MousePods, not verified on Linux.** `AAPClient._hello()` always sends HostConnect, and
`process()` starts `devmotion6` as soon as it is announced, with no product-ID check on that path, so the AirPods 3
path should apply unchanged. Still open: whether a Linux host gets the same announcements (and at which MTU), whether
the Max ignore SensorDataWX like AirPods 3, the 58-byte block layout and the real rate.

## 16. Standard AirPods (product ID 0x2030): sensors, the closed case, and taps on the case (macOS, December 2026)

Tested on one pair of standard (non-Pro) AirPods, Apple product ID `0x2030`, from macOS through
[AirPointer](https://github.com/musubipapi/airpointer)'s closed-case helper (SensorDataWX over AACP PSM `0x1001`).
Not tested from Linux or with MousePods itself.

**Sensor services are numbered one lower than on AirPods Pro.** Requesting services 11 and 12 (the AirPods Pro
accelerometer and gyroscope) only brings back 11, which here is the **gyroscope**. The accelerometer is service
**10**. So: standard AirPods 10 = accelerometer, 11 = gyroscope; AirPods Pro 11 = accelerometer, 12 = gyroscope.
The 28-byte report layout is the same. The first report that arrives tells the layout apart: 12 means Pro, 10 means
standard. Confidence: high (both streams verified at ~200 Hz each; gyro scale checked against still-to-still turns).

**Names.** The earbuds report the ModelName `AirPods`, and the case reports `Wireless Charging Case`
(AirPods Pro cases report `AirPods Charging Case` / `AirPods Pro Charging Case`). Code that matches
"airpods pro" or "charging case" with an "AirPods" prefix rejects them.

**Sensors keep streaming with the lid closed.** AirPointer's case `MTIC` request (its discovery, not ours) also
works on this case: with the buds inside and the lid closed, accelerometer and gyroscope keep streaming, so the
closed case can be used as a hand-held pointer. Needed in our tests: automatic ear detection off, and no phone
holding the connection.

**Gyroscope noise.** At rest the gyroscope reads 0.7–1.1 °/s of noise (AirPods Pro are quieter). A bias tracker
that waits for a still window below 0.35 °/s never updates; a 1.2 s window with a 1.4 °/s limit updates
regularly (37 times in a 99 s recording, 0 times with the stricter limit) and its mean is still good to about 0.07 °/s.

**Taps on the closed case, front versus back.** With the case held in the hand, a finger tap shows up in the
accelerometer (200 Hz) as a one- or two-sample impulse along a fixed body-frame direction, followed by an
immediate rebound. The sign tells which face was tapped:

| Event | Peak along the "front" direction | Shape |
|---|---|---|
| Tap on the front | +0.4 to +0.75 g | 1 sample, rebounds at once |
| Tap on the back | −0.7 to −2.4 g | 1–2 samples, rebounds by ≥ 40 % on the next sample |
| Pointing / fast flicks | changes of ≤ 0.2 g per sample | smooth, tens of ms |

A rule that worked: a drop of ≥ 0.5 g against the front direction within 1–2 samples, starting from a calm
sample (< 0.2 g change before it), with a ≥ 40 % rebound on the next sample, is a back tap; ignore front-tap
detection for 0.6 s after it (the back impulse rebounds forward and would look like a front tap). The front
direction is learned from three taps. On a labelled recording: back taps 20/20, double back taps 5/5,
front taps 0/5 mistaken for back, pointing and fast flicks 0 false back taps; about 1 in 10 back taps is
preceded by a faint front-like bump from the approaching finger. Across ~25 minutes of normal use there were 3
isolated false back taps and no false double. Confidence: medium (one pair, one person).

These findings come from a fork of AirPointer:
[qq3229311585-jpg/airpointer-private](https://github.com/qq3229311585-jpg/airpointer-private).

## Not isolated yet (honest list)

- Whether the Apple PnP DeviceID (`bluetooth:004C:…`) and the re-pair are needed. We changed it **before** the first success, together with the MTU; the MTU alone may be enough. **To test.**
- The meaning of `kadabra`, `mando`, `neorelay`, `iedrelay` and `cma` reports, and of feature reports 2–4: none of them has sent a single input report in our recordings so far (`cma` and `iedrelay` were never started).
- Byte 10 of the motion block (0 / 4).
- Whether other AirPods models with older firmware (AirPods 2, AirPods Pro 1) also use RemoteHID. AirPods Max (USB-C) do, as seen from macOS (§15); a Mac can answer this for any model it connects.

## Reproduce

```bash
git clone https://github.com/starman-tech/mousepods && cd mousepods
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python airpods_mouse_controller.py --diag      # prints live rates; no cursor control
.venv/bin/python -m unittest discover -s tests            # 37 tests, no hardware needed
```

The full day-by-day journal (in French), with every failed attempt, is in [JOURNAL.fr.md](JOURNAL.fr.md).

---

© 2026 Matteo Gaudioso (starman-tech). This document is licensed under [CC BY 4.0](LICENSE-CC-BY-4.0.txt): reuse is welcome **with credit**: *MousePods by Matteo Gaudioso (starman-tech), https://github.com/starman-tech/mousepods*.
