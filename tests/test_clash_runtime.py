import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("runtime", Path(__file__).resolve().parents[1] / "scripts/verify-clash-runtime.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class RuntimeTests(unittest.TestCase):
    def providers(self):
        return {n: {"behavior": "Domain", "format": "YamlRule", "vehicleType": "HTTP", "ruleCount": 10}
                for n in ("private", "direct", "proxy")}

    def test_counts_are_not_hardcoded(self):
        p = self.providers()
        p["proxy"]["ruleCount"] = 42
        self.assertEqual(runtime.check_providers(p)["proxy"], 42)

    def test_reject_empty_missing_or_wrong_provider(self):
        for field, value in (("ruleCount", 0), ("ruleCount", True), ("behavior", "Classical"),
                             ("format", "TextRule"), ("vehicleType", "File")):
            p = self.providers()
            p["proxy"][field] = value
            with self.assertRaises(ValueError):
                runtime.check_providers(p)
        with self.assertRaises(ValueError):
            runtime.check_providers({})

    def test_controller_restricted_to_loopback(self):
        for address in ("192.0.2.1:9090", "example.com:9090", "127.0.0.1:9090/path"):
            with self.assertRaises(ValueError):
                runtime.Controller({"external-controller": address})
        runtime.Controller({"external-controller": "127.0.0.1:9090"})


if __name__ == "__main__":
    unittest.main()
