# SPDX-License-Identifier: Apache-2.0
"""Nothing / CMF earbuds control channel ("NT LINK"), over classic Bluetooth RFCOMM.

No motion sensors here: Nothing earbuds (Ear (3a) checked) expose no IMU or head pose, their
spatial audio is a fixed (not head-tracked) effect. What the channel gives: battery, worn state,
noise control, EQ preset, gestures, low latency mode, spatial audio mode, firmware.

Protocol (little-endian), checked on Ear (3a) firmware 1.0.1.81 for every GET below:
    55 | 60 01 | cmd (2) | len (2) | seq | payload | crc (2)
  * cmd high byte: C0 get, F0 set, 40 reply to a get, 70 ack of a set, E0 / 60 pushed by the buds.
  * byte 1 bit 0x20: a CRC-16/MODBUS (init FFFF, poly A001 reflected) over everything before it.
  * the channel is the SDP record of UUID aeac4a03-dff5-498f-843a-34487cf133eb (15 on Ear (3a)).
Written from the protocol as documented by the community (MIT: sn99/nothing-linux,
pedrordgs/nothing-ear, r-witz/omarchy-nothing-ear) and checked on real earbuds; no code copied.
"""
from __future__ import annotations

import select
import socket
import threading
import time

SERVICE_UUID = "aeac4a03-dff5-498f-843a-34487cf133eb"
DEFAULT_CHANNEL = 15

GET_BATTERY, GET_INFO, GET_WEAR = 0xC007, 0xC006, 0xC00A
GET_ANC, SET_ANC = 0xC01E, 0xF00F
GET_EQ, SET_EQ = 0xC01F, 0xF010
GET_GESTURES = 0xC018
GET_EAR_DETECTION = 0xC00E
GET_LOW_LATENCY, SET_LOW_LATENCY = 0xC041, 0xF040
GET_FIRMWARE = 0xC042
GET_SPATIAL, SET_SPATIAL = 0xC04F, 0xF052
SET_RING = 0xF002

PUSH_BATTERY, PUSH_WEAR, PUSH_ANC = 0xE001, 0xE002, 0xE003

ANC_MODES = {1: "high", 2: "mid", 3: "low", 4: "adaptive", 5: "off", 7: "transparency"}
EQ_PRESETS = {0: "balanced", 1: "more bass", 2: "more treble", 3: "voice", 4: "custom"}
SIDES = {2: "left", 3: "right", 4: "case", 6: "both"}
GESTURES = {2: "double pinch", 3: "triple pinch", 7: "pinch and hold", 9: "double pinch and hold",
            0x0B: "pinch both"}
ACTIONS = {1: "none", 2: "play/pause", 8: "previous", 9: "next", 0x0B: "voice assistant",
           0x12: "volume up", 0x13: "volume down", 0x16: "noise control"}
SPATIAL = {(0, 0): "off", (1, 0): "fixed", (1, 1): "head tracked", (2, 0): "concert",
           (3, 0): "theatre", (4, 0): "game"}


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def frame(cmd: int, seq: int, payload: bytes = b"") -> bytes:
    body = bytes([0x55, 0x60, 0x01, cmd & 0xFF, cmd >> 8, len(payload) & 0xFF, len(payload) >> 8,
                  seq & 0xFF]) + bytes(payload)
    c = crc16_modbus(body)
    return body + bytes([c & 0xFF, c >> 8])


def split_frames(buf: bytes):
    """Bytes received -> ([(cmd, seq, payload)], bytes left for the next read). Frames with a
    bad CRC are dropped; bytes before a 0x55 are skipped."""
    out = []
    while True:
        i = buf.find(b"\x55")
        if i < 0:
            return out, b""
        buf = buf[i:]
        if len(buf) < 8:
            return out, buf
        n = buf[5] | buf[6] << 8
        has_crc = bool(buf[1] & 0x20)
        total = 8 + n + (2 if has_crc else 0)
        if len(buf) < total:
            return out, buf
        f, buf = buf[:total], buf[total:]
        if has_crc and crc16_modbus(f[:-2]) != (f[-2] | f[-1] << 8):
            continue
        out.append((f[3] | f[4] << 8, f[7], bytes(f[8:8 + n])))


# ------------------------------------------------------------------ payload decoders
def parse_battery(p: bytes) -> dict:
    """{side: (percent, charging)} — the case only while its lid is open."""
    out = {}
    for k in range(p[0] if p else 0):
        if 2 + 2 * k < len(p):
            side, v = p[1 + 2 * k], p[2 + 2 * k]
            out[SIDES.get(side, side)] = (v & 0x7F, bool(v & 0x80))
    return out


def parse_wear(p: bytes) -> dict:
    """{side: worn} for the buds; the case entry says it is there."""
    out = {}
    for k in range(p[0] if p else 0):
        if 2 + 2 * k < len(p):
            side, flags = p[1 + 2 * k], p[2 + 2 * k]
            out[SIDES.get(side, side)] = bool(flags & 0x04) if side in (2, 3) else bool(flags)
    return out


def parse_anc(p: bytes) -> str | None:
    for k in range(0, len(p) - 1, 3):
        if p[k] == 1:
            return ANC_MODES.get(p[k + 1], f"mode {p[k + 1]}")
    return None


def parse_gestures(p: bytes) -> list:
    """[(side, gesture, action)] as names (numbers when unknown)."""
    out = []
    for k in range(p[0] if p else 0):
        q = p[1 + 4 * k: 5 + 4 * k]
        if len(q) == 4:
            out.append((SIDES.get(q[0], q[0]), GESTURES.get(q[2], q[2]), ACTIONS.get(q[3], q[3])))
    return out


def parse_spatial(p: bytes) -> str | None:
    return SPATIAL.get(tuple(p[:2]), f"{p.hex()}") if len(p) >= 2 else None


# ------------------------------------------------------------------ client
class NothingBuds:
    """One RFCOMM connection to the earbuds. get()/set() wait for the matching reply; pushes
    (battery, worn, noise control changed, and any unknown E0xx) go to on_push(cmd, payload)."""

    def __init__(self, addr: str, channel: int = DEFAULT_CHANNEL, on_push=None, sock=None):
        self.addr, self.channel, self.on_push = addr, channel, on_push
        self.sock = sock
        self._seq = 0
        self._buf = b""
        self._lock = threading.Lock()

    def connect(self, timeout: float = 8.0):
        if self.sock is None:
            s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
            s.settimeout(timeout)
            s.connect((self.addr, self.channel))
            s.setblocking(False)
            self.sock = s
        return self

    def close(self):
        s, self.sock = self.sock, None
        if s:
            s.close()

    def _next_seq(self) -> int:
        self._seq = self._seq % 255 + 1
        return self._seq

    def poll(self, timeout: float = 0.0) -> list:
        """Read what arrived; pushes go to on_push. Returns every frame read."""
        frames = []
        end = time.monotonic() + timeout
        while True:
            r, _, _ = select.select([self.sock], [], [], max(0.0, end - time.monotonic()))
            if not r:
                return frames
            data = self.sock.recv(4096)
            if not data:
                raise ConnectionError("earbuds closed the channel")
            got, self._buf = split_frames(self._buf + data)
            for cmd, seq, payload in got:
                frames.append((cmd, seq, payload))
                if cmd >> 12 in (0xE, 0x6) and self.on_push:
                    self.on_push(cmd, payload)
            if time.monotonic() >= end:
                return frames

    def request(self, cmd: int, payload: bytes = b"", timeout: float = 2.0) -> bytes:
        """Send a get (C0xx) or set (F0xx); return the reply's payload (40xx / 70xx)."""
        with self._lock:
            seq = self._next_seq()
            self.sock.send(frame(cmd, seq, payload))
            want = cmd & 0x0FFF
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                for rcmd, rseq, rpl in self.poll(min(0.2, end - time.monotonic())):
                    if rseq == seq and (rcmd & 0x0FFF) == want and rcmd >> 12 in (0x4, 0x7):
                        return rpl
            raise TimeoutError(f"no reply to {cmd:04X}")

    # reads
    def battery(self):
        return parse_battery(self.request(GET_BATTERY))

    def worn(self):
        return parse_wear(self.request(GET_WEAR))

    def noise_control(self):
        return parse_anc(self.request(GET_ANC))

    def eq_preset(self):
        p = self.request(GET_EQ)
        return EQ_PRESETS.get(p[0], p[0]) if p else None

    def gestures(self):
        return parse_gestures(self.request(GET_GESTURES))

    def low_latency(self):
        p = self.request(GET_LOW_LATENCY)
        return bool(p) and p[0] == 1

    def spatial(self):
        return parse_spatial(self.request(GET_SPATIAL))

    def firmware(self):
        return self.request(GET_FIRMWARE).decode("ascii", "replace").strip()

    # settings
    def set_noise_control(self, mode: str):
        code = {v: k for k, v in ANC_MODES.items()}[mode]
        return self.request(SET_ANC, bytes([1, code, 0]))

    def set_low_latency(self, on: bool):
        return self.request(SET_LOW_LATENCY, bytes([1 if on else 2, 0]))

    def ring(self, on: bool, side: str = "both"):
        return self.request(SET_RING, bytes([{"both": 1, "left": 2, "right": 3}[side], 1 if on else 0]))
