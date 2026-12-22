import os
import unittest
from unittest import mock

import numpy as np

from app.core import tamper_onnx
from app.core.tamper_onnx import TamperScorer, ela_map


class FakeSession:
    def __init__(self, logit=2.0, fail=False):
        self.logit, self.fail, self.calls = logit, fail, []

    def get_inputs(self):
        return [type("I", (), {"name": "ela"})()]

    def run(self, _outputs, feed):
        if self.fail:
            raise RuntimeError("boom secret-prompt")
        self.calls.append(feed)
        return [np.array([[self.logit]], np.float32)]


def image(h=300, w=400):
    return (np.random.RandomState(0).rand(h, w, 3) * 255).astype(np.uint8)


class ElaTests(unittest.TestCase):
    def test_shape_range_and_determinism(self):
        a, b = ela_map(image()), ela_map(image())
        self.assertEqual(a.shape, (3, 224, 224))
        self.assertEqual(a.dtype, np.float32)
        self.assertTrue(0.0 <= a.min() and a.max() <= 1.0)
        np.testing.assert_array_equal(a, b)

    def test_large_image_is_capped(self):
        self.assertEqual(ela_map(image(2000, 2400)).shape, (3, 224, 224))


class FromEnvTests(unittest.TestCase):
    def test_unset_returns_none(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NPTEL_TAMPER_ONNX", None)
            self.assertIsNone(TamperScorer.from_env("nptel"))

    def test_missing_path_returns_none(self):
        with mock.patch.dict(os.environ, {"HSC_TAMPER_ONNX": "C:/nope/none.onnx"}):
            self.assertIsNone(TamperScorer.from_env("hsc"))

    def test_invalid_file_returns_none(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".onnx", delete=False) as fh:
            fh.write(b"not an onnx model")
        try:
            with mock.patch.dict(os.environ, {"HSC_TAMPER_ONNX": fh.name}):
                self.assertIsNone(TamperScorer.from_env("hsc"))
        finally:
            os.unlink(fh.name)

    def test_unknown_doc_type(self):
        self.assertIsNone(TamperScorer.from_env("sslc"))
        self.assertIsNone(TamperScorer.from_env(""))

    def test_doc_type_routing(self):
        seen = []
        with mock.patch.dict(os.environ, {"NPTEL_TAMPER_ONNX": "n.onnx", "HSC_TAMPER_ONNX": "h.onnx"}), \
                mock.patch.object(TamperScorer, "from_path", side_effect=lambda p, d: seen.append((p, d))):
            TamperScorer.from_env("nptel")
            TamperScorer.from_env("HSC")
        self.assertEqual(seen, [("n.onnx", "nptel"), ("h.onnx", "hsc")])


class ScoreTests(unittest.TestCase):
    def test_sigmoid_of_logit_and_input_shape(self):
        s = FakeSession(logit=2.0)
        p = TamperScorer(s, "nptel").score(image())
        self.assertAlmostEqual(p, 1 / (1 + np.exp(-2.0)), places=6)
        self.assertEqual(s.calls[0]["ela"].shape, (1, 3, 224, 224))

    def test_failure_returns_none_without_leaking(self):
        with self.assertLogs(tamper_onnx.logger, "WARNING") as logs:
            self.assertIsNone(TamperScorer(FakeSession(fail=True), "hsc").score(image()))
        self.assertNotIn("secret-prompt", "".join(logs.output))
        self.assertIn("RuntimeError", "".join(logs.output))


class ServiceIntegrationTests(unittest.TestCase):
    def _service(self, cls):
        svc = cls()
        svc._tamper_scorer_ready = False
        svc._tamper_scorer = None
        return svc

    def test_unset_keeps_heuristic_path(self):
        from app.services.nptel_service import NPTELVerificationService
        svc = self._service(NPTELVerificationService)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NPTEL_TAMPER_ONNX", None)
            self.assertIsNone(svc.onnx_tamper(image()))

    def test_each_service_uses_its_own_model(self):
        from app.services.hsc_service import HSCVerificationService
        from app.services.nptel_service import NPTELVerificationService
        built = []

        def fake_from_env(doc):
            built.append(doc)
            return TamperScorer(FakeSession(logit=0.0), doc)

        with mock.patch.object(TamperScorer, "from_env", side_effect=fake_from_env):
            n, h = self._service(NPTELVerificationService), self._service(HSCVerificationService)
            self.assertAlmostEqual(n.onnx_tamper(image()), 0.5)
            self.assertAlmostEqual(h.onnx_tamper(image()), 0.5)
            n.onnx_tamper(image())  # cached, not rebuilt
        self.assertEqual(built, ["nptel", "hsc"])


if __name__ == "__main__":
    unittest.main()
