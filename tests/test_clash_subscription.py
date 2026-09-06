import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from clash_subscription import validate_groups


def subscription(names=None):
    names = names or ["Example Reality", "Example HY2"]
    return {
        "proxies": [{"name": n, "type": "vless"} for n in names],
        "proxy-groups": [
            {"name": "PROXY", "type": "select", "proxies": ["AUTO", *names]},
            {"name": "AUTO", "type": "url-test", "proxies": names,
             "url": "http://cp.cloudflare.com", "interval": 300, "tolerance": 100, "lazy": True},
        ],
        "rules": ["MATCH,PROXY"],
    }


class GroupTests(unittest.TestCase):
    def test_dynamic_node_counts_and_names(self):
        for names in (["Custom Reality"], ["HY2 A", "HY2 B"], ["Asia: 节点", "EU", "Other", "Fourth"]):
            validate_groups(subscription(names))

    def test_reject_nested_groups_missing_nodes_and_bad_names(self):
        original = subscription()
        for mutate in (
            lambda c: c["proxy-groups"].append({"name": "automatic", "type": "fallback"}),
            lambda c: c["proxy-groups"][1].update(proxies=["PROXY"]),
            lambda c: c["proxy-groups"][0].update(proxies=["AUTO"]),
            lambda c: c["proxies"][0].update(name="AUTO"),
            lambda c: c["proxies"][0].update(name=c["proxies"][1]["name"]),
            lambda c: c["proxy-groups"][1].update(tolerance=150),
        ):
            cfg = copy.deepcopy(original)
            mutate(cfg)
            with self.assertRaises(ValueError):
                validate_groups(cfg)


if __name__ == "__main__":
    unittest.main()
