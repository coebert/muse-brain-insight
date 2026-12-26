"""Software tests only. Nothing here measures clinical accuracy."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from statistics_nmb import summary

from adjudication import covers, primary
from auxiliary import morphology, key_for, checked_groups, manifest, suppression_cv
import behaviour as b
import granada_link as g
from test_nmb import evidence
from roster import audit_roster, IDENTITY


class PrimaryEvidence(unittest.TestCase):
    def test_positive_must_belong_to_exact_crop(self):
        for updates in ({"command_s": 9.95}, {"positive_response_s": 18.1},
                        {"positive_response_s": 17.95}, {"positive_response_s": 12.15},
                        {"positive_response_s": 17, "command_s": 16.95}, {"evidence_start": -1}):
            self.assertFalse(covers({**evidence(), **updates}))

    def test_any_label_beside_persistence(self):
        one = primary([evidence(), {**evidence(1), "score": .2}], .5, 2)
        self.assertEqual(one["events"], 0)
        self.assertEqual(one["any_false_label"]["events"], 1)
        self.assertEqual(one["any_false_label"]["rate"], 1.)

    def test_abstention_is_not_success(self):
        for rows in ([], [dict(evidence(), score=None)], [dict(evidence(), stale=True)]):
            out = primary(rows, .5, 1)
            self.assertIsNone(out["any_false_label"]["rate"])
            self.assertIsNone(out["any_false_label"]["interval"])
        with self.assertRaises(ValueError):
            primary([dict(evidence(), subject=" ")], .5, 1)


class Roster(unittest.TestCase):
    def setUp(self):
        self.roster = [{k: v for k, v in evidence(i).items() if k not in ("score", "usable")} for i in range(2)]
        self.roster.append(dict(self.roster[0], subject="Y", recording="B",
                                recording_sha256="b"*64, linked_sha256="b"*64))
        self.rows = [{**{k: r[k] for k in IDENTITY}, "model_sha256": "c"*64, "score": .25, "reason": None}
                     for r in self.roster]

    def check(self, rows, coverage=.5):
        return audit_roster(self.roster, rows, model_sha256="c"*64, threshold=.5,
                            persistence=2, min_coverage=coverage)

    def test_denominator_and_exclusions(self):
        self.rows[0]["score"] = .6
        self.rows[2].update(score=None, reason="signal")
        out = self.check(self.rows)
        self.assertEqual((out["eligible_people"],out["scored_people"],out["observed_any_errors"]), (2,1,1))
        self.assertEqual(out["primary_rate"], 1)
        self.assertEqual(out["persistent_episodes"], 0)
        self.assertAlmostEqual(out["time_coverage"], 2/3)
        self.assertEqual(out["abstention_intervals"], {"signal":1})
        self.assertIsNone(self.check(self.rows, .8)["primary_rate"])
        self.roster[-1]["stale"] = True
        with self.assertRaises(ValueError):
            self.check(self.rows)
        self.assertEqual(self.check(self.rows[:2])["excluded_intervals"], 1)

    def test_missing_or_tainted_inputs(self):
        for bad in (self.rows[:2], self.rows + self.rows[:1],
                    *[[{**self.rows[0], **edit}, *self.rows[1:]] for edit in
                      [dict(model_sha256="f"*64),dict(positive_response_s=12),dict(score=None),
                       dict(score=float("nan")),dict(start=12),dict(score=True),dict(reason="signal")]]):
            with self.assertRaises(ValueError):
                self.check(bad)
        self.roster[0]["score"] = .65
        with self.assertRaises(ValueError):
            self.check(self.rows)

    def test_no_errors_versus_no_information(self):
        self.assertGreater(self.check(self.rows)["primary_exact95"][1], .5)
        blank = self.check([dict(r, score=None, reason="uncertain") for r in self.rows])
        self.assertIsNone(blank["observed_any_errors"])
        self.assertIsNone(blank["primary_rate"])
        self.roster = []
        self.assertIsNone(self.check([])["primary_exact95"])

    def test_ownership_overlap_and_denominator(self):
        for edit in ({"subject":"Z"}, {"recording":"C"}, {"start":17}, {"stop":17}):
            orig = self.roster[1]
            self.roster[1] = {**orig, **edit}
            with self.assertRaises(ValueError):
                self.check([self.rows[0], {**self.rows[1], **edit}, self.rows[2]])
            self.roster[1] = orig
        with self.assertRaises(ValueError):
            self.check(self.rows, 0)


class Anatomy(unittest.TestCase):
    def test_pairing(self):
        rows = [("Anes1.mat", "ANES1.edf", ("L","R"), None),
                ("Anes1.mat", "AWAKE1.edf", ("L","R"), None),
                ("Awake2.mat", "AWAKE2.edf", ("L","R"), None),
                ("Anes2.mat", "ANES2.edf", ("L","R"), None)]
        pairs, n = checked_groups(rows)
        self.assertEqual((list(pairs), n), ([2], 1))
        with self.assertRaises(ValueError):
            key_for("Anes2.mat", "ANES1.edf")
        with self.assertRaises(ValueError):
            manifest("doorn", [])

    def test_scale_and_dropout(self):
        a = np.random.default_rng(1).normal(size=(2,12500))
        np.testing.assert_allclose(morphology(a), morphology(-2.5*a))
        for invalid in (a[:1], a * np.nan, a * 0):
            with self.assertRaises(ValueError):
                morphology(invalid)

    def test_frequency_stress(self):
        from band_check import attenuate
        t = np.arange(12500)/250
        x = np.stack([np.sin(2*np.pi*f*t) for f in (5,35)])
        np.testing.assert_allclose(attenuate(x,1), x, atol=1e-9)
        y = attenuate(x,0)
        self.assertLess(np.max(abs(y[1,1000:-1000])), .01)
        self.assertLess(np.max(abs(x[0,1000:-1000]-y[0,1000:-1000])), .01)
        with self.assertRaises(ValueError):
            attenuate(x,2)

    def test_folds(self):
        rng = np.random.default_rng(11)
        groups = {j: [(y, True, None, rng.normal(size=(2,12500))) for y in [0,1]] for j in range(4)}
        with tempfile.TemporaryDirectory() as folder:
            result = suppression_cv(groups, Path(folder))
        self.assertEqual(result["2"]["participants"], 4)
        self.assertEqual(result["2"]["n"], 8)


def example():
    trial = dict(block="1", trial_number="1", stim="1", responded="1", accuracy="0",
                 response_outcome="incorrect", RT="300", theta_power="2", alpha_power="2",
                 log_theta_alpha="0")
    cue = dict(block="1", trial="1", value="S 4", sample="5000", onset="5", response_code="1",
               stimulus_code="1", response_time="300", accuracy="0")
    press = dict(trial="n/a", value="S 32", sample="5300", onset="5.3")
    return trial, cue, press


class Alignment(unittest.TestCase):
    def test_partition(self):
        p = g.partition(range(1, 33))
        self.assertEqual(p, g.partition(range(32, 0, -1)))
        self.assertEqual(g.Counter(p.values()), dict(train=16, choice=4, cal=4, test=8))
        with self.assertRaises(ValueError):
            g.partition(range(1, 32))

    def test_incorrect_response_and_s32(self):
        t, cue, press = example()
        result, _ = g.reconcile([t], [cue, press])
        self.assertEqual(result[0][1:], (0, False))
        for edit in (dict(value="S 34"), dict(value="S 64"), dict(value="Buffer Overflow"),
                     dict(sample="5304", onset="5.304")):
            self.assertFalse(g.reconcile([t], [cue, {**press, **edit}])[0])

    def test_no_ambiguous_trials(self):
        t, cue, press = example()
        for rows in ([cue, cue], [cue, press, press], [cue, dict(press, onset="6")]):
            with self.assertRaises(ValueError):
                g.reconcile([t], rows)
        with self.assertRaises(ValueError):
            g.reconcile([{**t, "accuracy": "1"}], [cue, press])

    def test_preceding_press_and_omissions(self):
        t, cue, press = example()
        result, _ = g.reconcile([t], [dict(press, sample="3200", onset="3.2"), cue, press])
        self.assertTrue(result[0][2])
        skip = dict(t, response_outcome="noresponse", responded="0", RT="NaN", accuracy="NaN")
        missed = dict(cue, response_time="0", accuracy="n/a", response_code="n/a")
        more = dict(cue, trial="2", sample="10000", onset="10")
        self.assertFalse(g.reconcile([skip], [missed])[0])
        self.assertFalse(g.reconcile([skip], [missed, press, more])[0])
        self.assertEqual(g.reconcile([skip], [missed, more])[0][0][1], 1)

    def test_following_and_reused_cues(self):
        from sensitivity_02 import flags
        from collections import Counter
        t = dict(theta_alpha_ratio="2", cutoff_high_67="2")
        cue = dict(sample="100", response_time="150")
        self.assertEqual(flags(t, cue, 251, Counter({250:1})), ())
        self.assertEqual(flags(t, cue, 250, Counter({250:2})), ("another_cue","nonunique_latency"))
        self.assertEqual(flags(t, dict(cue, response_time="0"), 4000, Counter()), ("another_cue",))
        self.assertEqual(flags(dict(t,theta_alpha_ratio="1"), dict(cue,response_time="1"),
                               None,Counter({101:1})), ("below_67th","short_latency"))

    def test_metric_ties(self):
        y = np.array([1,0,1,0,1])
        p = np.array([.6,.6,.4,.5,.7])
        score = b.metrics(y, p)
        self.assertAlmostEqual(score["auroc"], summary(y,p)["auc"])
        self.assertAlmostEqual(score["ap"], summary(y,p)["ap"])
        self.assertIsNone(b.metrics(y*0, p)["auroc"])
        with self.assertRaises(ValueError):
            b.metrics(y, p * np.nan)

    def test_checkpoint_and_graph(self):
        x = np.random.default_rng(1).normal(size=(26, 2))
        y = np.arange(len(x)) % 2
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            for k in b.CANDIDATES:
                model, _ = b.fit_model(k, x[:12], y[:12])
                b.calibrate(model, x[12:18], y[12:18])
                spec = b.parity(model, x[18:], out)
                self.assertLess(spec["max_abs"], 1e-5)
                path = out / (k + ".pt")
                b.torch.save(model.state_dict(), path)
                expected = b.checksum(path)
                np.testing.assert_array_equal(b.predict(model, x), b.predict(b.restore(out,k,expected), x))
                path.write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    b.restore(out,k,expected)


if __name__ == "__main__":
    unittest.main()
