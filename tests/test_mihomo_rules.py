"""Optional real-core regression, isolated from the user's running client."""
import json
import os
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import ProxyHandler, build_opener


@unittest.skipUnless(os.environ.get("MIHOMO_BIN"), "Set MIHOMO_BIN to run isolated real-core tests")
class MihomoRulesTests(unittest.TestCase):
    def test_domain_payload_requires_domain_behavior(self):
        for behavior, expected_count in (("classical", 0), ("domain", 2)):
            with self.subTest(behavior=behavior), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                (base / "proxy.yaml").write_text("payload:\n  - '+.example.com'\n  - '+.example.org'\n")
                with socket.socket() as reserve:
                    reserve.bind(("127.0.0.1", 0))
                    port = reserve.getsockname()[1]
                config = {
                    "external-controller": f"127.0.0.1:{port}", "allow-lan": False,
                    "mode": "rule", "dns": {"enable": False},
                    "rule-providers": {"proxy": {"type": "file", "behavior": behavior,
                        "format": "yaml", "path": "./proxy.yaml"}},
                    "rules": ["RULE-SET,proxy,DIRECT", "MATCH,DIRECT"],
                }
                (base / "config.yaml").write_text(json.dumps(config))
                process = subprocess.Popen([os.environ["MIHOMO_BIN"], "-d", tmp, "-f", str(base / "config.yaml")],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    opener = build_opener(ProxyHandler({}))
                    deadline = time.monotonic() + 10
                    count = None
                    while time.monotonic() < deadline and process.poll() is None:
                        try:
                            with opener.open(f"http://127.0.0.1:{port}/providers/rules", timeout=1) as response:
                                p = json.load(response)["providers"].get("proxy", {})
                            count = p.get("ruleCount")
                            if count == expected_count:
                                break
                        except (OSError, KeyError, ValueError):
                            pass
                        time.sleep(0.1)
                    self.assertEqual(count, expected_count)
                finally:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    unittest.main()
