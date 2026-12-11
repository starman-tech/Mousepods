# AirPods Max (USB-C) sensor catalog (RemoteHID devices, read from macOS)

Read from the macOS IORegistry with real AirPods Max (USB-C) (product ID `0x201F`, firmware `7E108`) connected to a Mac (macOS 26.5.2). macOS creates one `IOHIDUserDevice` per RemoteHID service, with `Transport = BT-AACP`, the service name in `AccessoryService` and the complete report descriptor (see [DISCOVERIES.md §15](DISCOVERIES.md#15-reading-a-models-remotehid-catalog-from-a-mac-airpods-max-usb-c-november-2026)).
Raw data: [`captures/airpodsmax_usbc_remotehid_ioreg.json`](../captures/airpodsmax_usbc_remotehid_ioreg.json). Reports decoded by `mousepods_web.hid_reports()`, as in [AIRPODS3-SENSORS.md](AIRPODS3-SENSORS.md).

Not visible from macOS: the RemoteHID device numbers (1–8 on AirPods 3) and the size of each DeviceConnect announcement.

| Service | Primary usage | Report descriptor | MaxReportSize | Extra keys | Compared with AirPods 3 |
|---|---|---|---|---|---|
| `devmotion6` | `0xff0c:0x0011` | 96 B | 182 | PrimaryVendorUsages, BR | byte-identical to [`devmotion6`](AIRPODS3-SENSORS.md#7--devmotion6) |
| `accel` | `0x0020:0x0073` | 133 B | 28 | BR | byte-identical to [`accel`](AIRPODS3-SENSORS.md#4--accel) |
| `gyro` | `0x0020:0x007a` | 133 B | 28 | BR | byte-identical to [`gyro`](AIRPODS3-SENSORS.md#5--gyro) |
| `cma` | `0xff00:0x0035` | 62 B | 182 | BR | byte-identical to [`cma`](AIRPODS3-SENSORS.md#6--cma) |
| `B2PRelayHIDDevice` | `0xffcc:0x0001` | 136 B | — | — | not on AirPods 3 |

AirPods 3 services that the Max do not expose: `kadabra`, `mando`, `neorelay`, `iedrelay`. All five services carry the same `LocationID` (2), where AirPods 3 report one per bud. A guess, not verified: the missing relay services serve the link between two buds, which a single headset does not have.

## Devices

### `devmotion6`

*Fused motion (attitude, gyro, gravity, acceleration). Used for head tracking.* Same descriptor as on AirPods 3 ([§7](AIRPODS3-SENSORS.md#7--devmotion6)).

| Report | ID | Bits | Usages |
|---|---|---|---|
| input | 1 | 64 | 0xff0c:0x0011, 0xff00:0x0023, 0xff15:0x0004 |
| input | 1 | 1456 | 0xff0c:0x000d |
| input | 2 | 1456 | 0xff0c:0x000e |
| feature | 1 | 32 | Report Interval |
| feature | 2 | 32 | Report Latency |
| feature | 3 | 32 | 0xff15:0x0001 |
| feature | 4 | 32 | Max FIFO Events |
| feature | 255 | 1792 | 0xff15:0x0020 |

<details><summary>Raw HID report descriptor</summary>

```
06 0c ff 09 11 a1 01 06 00 ff 09 23 a1 00 85 01 06 15 ff 09 04 95 01 75 40 81 02 06 0c ff 09 0d 76 b0 05 81 02 85 02 09 0e 81 02 c0 85 01 05 20 0a 0e 03 75 20 b1 02 85 02 0a 1b 03 b1 02 06 15 ff 0a 01 00 85 03 b1 02 85 04 05 20 0a 1a 03 b1 02 85 ff 06 15 ff 0a 20 00 75 08 95 e0 b1 02 c0
```
</details>

### `accel`

*Accelerometer (standard HID Sensor)* Same descriptor as on AirPods 3 ([§4](AIRPODS3-SENSORS.md#4--accel)).

| Report | ID | Bits | Usages |
|---|---|---|---|
| input | 1 | 32 | 3D accelerometer, Accel. X |
| input | 1 | 32 | Accel. Y |
| input | 1 | 32 | Accel. Z |
| input | 1 | 32 | Timestamp |
| input | 1 | 2 | 0xff0c:0x0009 |
| input | 1 | 1 | 0xff0c:0x000a |
| input | 1 | 5 | — |
| input | 1 | 16 | 0xff0c:0x000b |
| input | 1 | 64 | 0xff00:0x0023, 0xff15:0x0002 |
| feature | 1 | 32 | Report Interval |
| feature | 2 | 32 | Report Latency |
| feature | 3 | 32 | 0xff15:0x0001 |
| feature | 4 | 32 | Max FIFO Events |

<details><summary>Raw HID report descriptor</summary>

```
05 20 09 73 a1 01 85 01 27 ff ff ff 7f 17 00 00 00 80 55 0b 0a 53 04 75 20 95 01 81 02 0a 54 04 81 02 0a 55 04 81 02 55 0e 0a 34 04 81 02 06 0c ff 09 09 24 14 45 02 75 02 81 02 55 00 45 01 09 0a 75 01 81 02 75 05 81 01 09 0b 44 75 10 81 02 06 00 ff 09 23 a1 00 06 15 ff 09 02 75 40 81 02 c0 05 20 0a 0e 03 75 20 b1 02 85 02 0a 1b 03 b1 02 06 15 ff 0a 01 00 85 03 b1 02 85 04 05 20 0a 1a 03 b1 02 c0
```
</details>

### `gyro`

*Gyrometer (standard HID Sensor)* Same descriptor as on AirPods 3 ([§5](AIRPODS3-SENSORS.md#5--gyro)).

| Report | ID | Bits | Usages |
|---|---|---|---|
| input | 1 | 32 | 3D gyroscope, Angular velocity X |
| input | 1 | 32 | Angular velocity Y |
| input | 1 | 32 | Angular velocity Z |
| input | 1 | 32 | Timestamp |
| input | 1 | 2 | 0xff0c:0x0009 |
| input | 1 | 1 | 0xff0c:0x000a |
| input | 1 | 5 | — |
| input | 1 | 16 | 0xff0c:0x000b |
| input | 1 | 64 | 0xff00:0x0023, 0xff15:0x0002 |
| feature | 1 | 32 | Report Interval |
| feature | 2 | 32 | Report Latency |
| feature | 3 | 32 | 0xff15:0x0001 |
| feature | 4 | 32 | Max FIFO Events |

<details><summary>Raw HID report descriptor</summary>

```
05 20 09 7a a1 01 85 01 27 ff ff ff 7f 17 00 00 00 80 55 0b 75 20 95 01 0a 57 04 81 02 0a 58 04 81 02 0a 59 04 81 02 55 0e 0a 34 04 81 02 06 0c ff 09 09 24 14 45 02 75 02 81 02 55 00 45 01 09 0a 75 01 81 02 75 05 81 01 09 0b 44 75 10 81 02 06 00 ff 09 23 a1 00 06 15 ff 09 02 75 40 81 02 c0 05 20 0a 0e 03 75 20 b1 02 85 02 0a 1b 03 b1 02 06 15 ff 0a 01 00 85 03 b1 02 85 04 05 20 0a 1a 03 b1 02 c0
```
</details>

### `cma`

*CoreMotion activity (CMA)* Same descriptor as on AirPods 3 ([§6](AIRPODS3-SENSORS.md#6--cma)).

| Report | ID | Bits | Usages |
|---|---|---|---|
| input | 1 | 1456 | 0xff00:0x0035, 0xff00:0x0023, 0xff15:0x000d |
| feature | 1 | 32 | Report Interval |
| feature | 2 | 32 | Report Latency |
| feature | 3 | 32 | 0xff15:0x0001 |
| feature | 4 | 32 | Max FIFO Events |

<details><summary>Raw HID report descriptor</summary>

```
06 00 ff 09 35 a1 01 09 23 a1 00 85 01 06 15 ff 09 0d 95 01 76 b0 05 81 02 c0 05 20 0a 0e 03 75 20 b1 02 85 02 0a 1b 03 b1 02 06 15 ff 0a 01 00 85 03 b1 02 85 04 05 20 0a 1a 03 b1 02 c0
```
</details>

### `B2PRelayHIDDevice`

*Vendor relay "B2PRelayHIDDevice" (purpose unknown)*

| Report | ID | Bits | Usages |
|---|---|---|---|
| input | 2 | 256 | 0xffcc:0x0001, 0xffcc:0x0020 |
| input | 3 | 384 | 0xffcc:0x0030 |
| input | 4 | 512 | 0xffcc:0x0040 |
| input | 5 | 640 | 0xffcc:0x0050 |
| input | 6 | 768 | 0xffcc:0x0060 |
| input | 7 | 896 | 0xffcc:0x0070 |
| input | 8 | 1024 | 0xffcc:0x0080 |
| input | 9 | 1152 | 0xffcc:0x0090 |
| input | 10 | 1280 | 0xffcc:0x00a0 |
| input | 11 | 1408 | 0xffcc:0x00b0 |
| input | 12 | 1536 | 0xffcc:0x00c0 |
| input | 13 | 1664 | 0xffcc:0x00d0 |
| input | 14 | 1792 | 0xffcc:0x00e0 |

Vendor page `0xFFCC`. Input reports 2 to 14 grow by 16 bytes each (32 to 224 bytes of opaque payload); report ID 15 is declared with no main item. It has no feature reports, so no `Report Interval`: it cannot be started the way the motion services are. Its purpose is unknown.

<details><summary>Raw HID report descriptor</summary>

```
06 cc ff 15 00 26 ff 00 75 08 09 01 a1 01 85 02 09 20 95 20 82 22 01 85 03 09 30 95 30 82 22 01 85 04 09 40 95 40 82 22 01 85 05 09 50 95 50 82 22 01 85 06 09 60 95 60 82 22 01 85 07 09 70 95 70 82 22 01 85 08 09 80 95 80 82 22 01 85 09 09 90 95 90 82 22 01 85 0a 09 a0 95 a0 82 22 01 85 0b 09 b0 95 b0 82 22 01 85 0c 09 c0 95 c0 82 22 01 85 0d 09 d0 95 d0 82 22 01 85 0e 09 e0 95 e0 82 22 01 85 0f 09 f0 c0
```
</details>

---

© 2026 [lefotugrapher](https://github.com/lefotugrapher), for MousePods by Matteo Gaudioso (starman-tech). This document is licensed under [CC BY 4.0](LICENSE-CC-BY-4.0.txt), like the rest of the project's documentation.
