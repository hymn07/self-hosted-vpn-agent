import importlib.util
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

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

    def test_asset_http_response(self):
        sock = Mock()
        sock.makefile.return_value = BytesIO(b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\nabc")
        self.assertEqual(runtime.fetch_asset(sock, "request", "example.com"), b"abc")
        sock.makefile.return_value = BytesIO(b"HTTP/1.1 302 Found\r\n\r\n")
        with self.assertRaises(ValueError):
            runtime.fetch_asset(sock, "request", "example.com")

    def test_font_requires_expected_host_and_complete_woff2(self):
        path = b"/s/materialsymbolsoutlined/v1/test.woff2"
        css = b"url(https://fonts.gstatic.com" + path + b")"
        font = b"wOF2" + bytes(4) + (48).to_bytes(4, "big") + bytes(36)
        with patch.object(runtime, "probe", side_effect=[css, font]) as probe:
            runtime.probe_font(None, 1234)
            self.assertEqual(probe.call_args.args[-1], path.decode())
        for body in (font[:-1], b"<html>" + font, font + b"x"):
            with patch.object(runtime, "probe", side_effect=[css, body]), self.assertRaises(ValueError):
                runtime.probe_font(None, 1234)
        for body in (css.replace(b"fonts.gstatic.com", b"example.com"), css.replace(b"v1", b"..")):
            with patch.object(runtime, "probe", return_value=body) as probe, self.assertRaises(ValueError):
                runtime.probe_font(None, 1234)
            self.assertEqual(probe.call_count, 1)

    def test_controller_restricted_to_loopback(self):
        for address in ("192.0.2.1:9090", "example.com:9090", "127.0.0.1:9090/path"):
            with self.assertRaises(ValueError):
                runtime.Controller({"external-controller": address})
        runtime.Controller({"external-controller": "127.0.0.1:9090"})


if __name__ == "__main__":
    unittest.main()
