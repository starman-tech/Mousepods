# SPDX-License-Identifier: Apache-2.0
"""Nothing earbuds control channel (nothing_buds.py): framing, CRC, payloads as answered by a
real Ear (3a) (firmware 1.0.1.81), and the request / push loop over a fake socket.

Run:  python -m unittest tests.test_nothing_buds -v
"""
import os
import socket
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import nothing_buds as nb  # noqa: E402


def reply(cmd, seq, payload):
    return nb.frame(cmd, seq, bytes.fromhex(payload))


class Framing(unittest.TestCase):
    def test_battery_request_bytes(self):
        self.assertEqual(nb.frame(nb.GET_BATTERY, 1).hex(), "5560010" "7c0000001acdf")

    def test_split_handles_noise_partial_and_bad_crc(self):
        a, b = reply(0x4007, 1, "02025a035a"), reply(0x4042, 2, "312e302e312e3831")
        bad = bytearray(reply(0x401F, 3, "00"))
        bad[-1] ^= 0xFF
        frames, rest = nb.split_frames(b"\x00\x01" + a + bytes(bad) + b[:6])
        self.assertEqual(frames, [(0x4007, 1, bytes.fromhex("02025a035a"))])
        frames, rest = nb.split_frames(rest + b[6:])
        self.assertEqual(frames, [(0x4042, 2, b"1.0.1.81")])
        self.assertEqual(rest, b"")

    def test_push_without_crc(self):
        frames, _ = nb.split_frames(bytes.fromhex("5500010de0020000" "0100"))
        self.assertEqual(frames, [(0xE00D, 0, b"\x01\x00")])


class Payloads(unittest.TestCase):
    """Real answers of an Ear (3a)."""

    def test_battery(self):
        self.assertEqual(nb.parse_battery(bytes.fromhex("02025a035a")),
                         {"left": (90, False), "right": (90, False)})
        self.assertEqual(nb.parse_battery(bytes.fromhex("0104c5")), {"case": (69, True)})

    def test_worn(self):
        self.assertEqual(nb.parse_wear(bytes.fromhex("03028c038c0401")),
                         {"left": True, "right": True, "case": True})
        self.assertEqual(nb.parse_wear(bytes.fromhex("0202880388")), {"left": False, "right": False})

    def test_noise_control_gestures_spatial(self):
        self.assertEqual(nb.parse_anc(bytes.fromhex("010100020100")), "high")
        g = nb.parse_gestures(bytes.fromhex("0c0201020903010209020103080301030802010716030107160201092503010925"
                                            "02010b2503010b2502010c0103010c01"))
        self.assertEqual(len(g), 12)
        self.assertEqual(g[0], ("left", "double pinch", "next"))
        self.assertEqual(g[4], ("left", "pinch and hold", "noise control"))
        self.assertEqual(g[8], ("left", "pinch both", 0x25))
        self.assertEqual(nb.parse_spatial(b"\x01\x00"), "fixed")


class FakeBuds:
    """Answers GETs like the Ear (3a) did; can also push."""
    ANSWERS = {nb.GET_BATTERY: "02025a035a", nb.GET_FIRMWARE: "312e302e312e3831", nb.GET_ANC: "010100020100",
               nb.GET_LOW_LATENCY: "02", nb.GET_SPATIAL: "0100", nb.GET_WEAR: "03028c038c0401",
               nb.SET_LOW_LATENCY: ""}

    def __init__(self):
        self.ours, self.theirs = socket.socketpair()
        self.ours.setblocking(False)

    def serve(self, push=None):
        data = self.theirs.recv(4096)
        for cmd, seq, _ in nb.split_frames(data)[0]:
            if push:
                self.theirs.send(push)
            self.theirs.send(reply((cmd & 0x0FFF) | (0x4000 if cmd >> 12 == 0xC else 0x7000), seq,
                                   self.ANSWERS[cmd]))


class Client(unittest.TestCase):
    def setUp(self):
        self.fake = FakeBuds()
        self.pushes = []
        self.buds = nb.NothingBuds("00:00:00:00:00:00", sock=self.fake.ours,
                                   on_push=lambda c, p: self.pushes.append((c, p)))
        self.addCleanup(self.fake.theirs.close)
        self.addCleanup(self.buds.close)

    def ask(self, fn, push=None):
        import threading
        t = threading.Thread(target=self.fake.serve, args=(push,))
        t.start()
        try:
            return fn()
        finally:
            t.join(2)

    def test_reads(self):
        self.assertEqual(self.ask(self.buds.battery), {"left": (90, False), "right": (90, False)})
        self.assertEqual(self.ask(self.buds.firmware), "1.0.1.81")
        self.assertEqual(self.ask(self.buds.noise_control), "high")
        self.assertFalse(self.ask(self.buds.low_latency))
        self.assertEqual(self.ask(self.buds.spatial), "fixed")

    def test_push_arriving_before_the_reply(self):
        push = nb.frame(nb.PUSH_WEAR, 0, bytes.fromhex("0202880388"))
        self.assertEqual(self.ask(self.buds.worn, push), {"left": True, "right": True, "case": True})
        self.assertEqual(self.pushes, [(nb.PUSH_WEAR, bytes.fromhex("0202880388"))])

    def test_set_waits_for_its_ack(self):
        self.assertEqual(self.ask(lambda: self.buds.set_low_latency(True)), b"")

    def test_timeout(self):
        with self.assertRaises(TimeoutError):
            self.buds.request(nb.GET_BATTERY, timeout=0.2)


if __name__ == "__main__":
    unittest.main()
