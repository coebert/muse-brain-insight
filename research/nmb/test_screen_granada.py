"""Software fixtures for screening public metadata. These never measure clinical accuracy."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import screen_granada as g


def table(*rows):
    header = "onset sample value response_time response_code accuracy".split()
    return "\n".join(["\t".join(header), *("\t".join(row.split()) for row in rows)])


def fixture(hz=1000, pair=True, n=1):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        for j in range(n):
            base = f"test{j}/eeg/test{j}_task-cues"
            z.writestr(base + "_events.tsv", table("1 1000 S4 250 1 1", "1.25 1250 S32 n/a n/a n/a"))
            z.writestr(base + "_eeg.json", json.dumps({"SamplingFrequency": hz}))
            z.writestr(base + "_eeg.set", b"")
            if pair:
                z.writestr(base + "_eeg.fdt", b"")
    return buf.getvalue()


class TestPublicScreen(unittest.TestCase):
    def test_both_left_markers_and_wrong_answers(self):
        result = g.tally(table("1 1000 S4 240 1 0", "1.241 1241 S32 n/a n/a n/a",
                               "3 3000 S5 143 1 1", "3.143 3143 S34 n/a n/a n/a",
                               "5 5000 S8 270 2 1", "5.27 5270 S64 n/a n/a n/a"))
        self.assertEqual([result[k] for k in ("near_S32", "near_S34", "near_S64")], [1, 1, 1])
        self.assertEqual(result["latencies"], 3)

    def test_separate_omission_interruption_unknown_and_unmatched(self):
        result = g.tally(table("1 1000 S4 0 n/a n/a", "2 2000 S4 4500 1 1",
                               "3 3000 S4 323 2 1", "4 4003 boundary n/a n/a n/a"))
        self.assertEqual(result["no_recorded_response"], 1)
        self.assertEqual(result["interruptions"], 1)
        self.assertEqual(result["time_discrepancies"], 1)
        self.assertEqual(result["unresolved"], 1)
        self.assertEqual(result["right"], 1)
        self.assertEqual(result["near_S64"], 0)

    def test_malformed_and_nonfinite(self):
        for t in (table(), "onset\tsample\n1\t2\n", table("nan 500 S9 n/a n/a n/a")):
            with self.assertRaises(ValueError):
                g.tally(t)

    def test_pairing_and_rate(self):
        self.assertEqual(g.screen(io.BytesIO(fixture()))["tables"], 1)
        for raw in (fixture(hz=500), fixture(pair=False), fixture(n=0)):
            with self.assertRaises(ValueError):
                g.screen(io.BytesIO(raw))

    def test_complete_local_and_checksum(self):
        with tempfile.TemporaryDirectory() as folder:
            data = fixture(n=32)
            file = Path(folder) / "fixture.zip"
            file.write_bytes(data)
            with patch.dict(g.ARCHIVES, {file.name: (len(data), hashlib.md5(data).hexdigest())}, clear=True):
                result = g.audit(Path(folder))
                self.assertFalse(result["training_eligible"])
                self.assertEqual(result["counts"]["near_S34"], 0)
                self.assertNotIn("test0", str(result))
                file.write_bytes(b"Z" + data[1:])
                with self.assertRaises(ValueError):
                    g.audit(Path(folder))

    def test_no_silent_complete_download(self):
        with patch.object(g, "urlopen") as connect:
            response = connect.return_value.__enter__.return_value
            response.status = 200
            stream = g.PublicMetadata(next(iter(g.ARCHIVES)))
            with self.assertRaises(ValueError):
                stream.read(4)
            response.read.assert_not_called()

    def test_public_zip64_range_positions_and_stale_reply(self):
        # Simulate a file larger than 4 GiB with a tiny local mock for the bytes requested.
        name = next(iter(g.ARCHIVES))
        size = g.ARCHIVES[name][0]
        stream = g.PublicMetadata(name)
        with patch.object(g, "urlopen") as connect:
            response = connect.return_value.__enter__.return_value
            response.status = 206
            response.headers = {"Content-Range": f"bytes {size-131072}-{size-1}/{size}"}
            response.read.return_value = b"_" * 131068 + b"tail"
            stream.seek(-4, 2)
            self.assertEqual(stream.read(), b"tail")
            stream.seek(size-3)
            self.assertEqual(stream.read(2), b"ai")
            self.assertEqual(connect.call_count, 1)
            stream.seek(0)
            with self.assertRaises(ValueError):
                stream.read(40)

    def test_incomplete_collection(self):
        with patch.object(g, "screen_public", return_value=g.Counter(tables=1)):
            with self.assertRaises(ValueError):
                g.audit()


if __name__ == "__main__":
    unittest.main()
