import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from clash_subscription import validate_groups, validate_routing


def subscription(names=None):
    names = names or ["Example Reality", "Example HY2"]
    return {
        "proxies": [{"name": n, "type": "vless"} for n in names],
        "proxy-groups": [
            {"name": "PROXY", "type": "select", "proxies": ["AUTO", *names]},
            {"name": "AUTO", "type": "fallback", "proxies": names,
             "url": "https://www.gstatic.com/generate_204", "interval": 60,
             "timeout": 5000, "max-failed-times": 5, "lazy": False},
        ],
        "rules": ["MATCH,PROXY"],
    }


class GroupTests(unittest.TestCase):
    def test_dynamic_node_counts_and_names(self):
        for names in (["Custom Reality"], ["HY2 A", "HY2 B"], ["Asia: 节点", "EU", "Other", "Fourth"]):
            validate_groups(subscription(names))

    def test_order_by_protocol_not_name(self):
        cfg = subscription(["Reality in name only", "custom", "third"])
        cfg["proxies"][1]["reality-opts"] = {"public-key": "example"}
        with self.assertRaises(ValueError):
            validate_groups(cfg)
        cfg["proxy-groups"][1]["proxies"] = ["custom", "Reality in name only", "third"]
        validate_groups(cfg)

    def test_reject_nested_groups_missing_nodes_and_bad_names(self):
        original = subscription()
        for mutate in (
            lambda c: c["proxy-groups"].append({"name": "automatic", "type": "fallback"}),
            lambda c: c["proxy-groups"][1].update(proxies=["PROXY"]),
            lambda c: c["proxy-groups"][0].update(proxies=["AUTO"]),
            lambda c: c["proxies"][0].update(name="AUTO"),
            lambda c: c["proxies"][0].update(name=c["proxies"][1]["name"]),
            lambda c: c["proxy-groups"][1].update(tolerance=150),
            lambda c: c["proxy-groups"][1].update(type="url-test"),
            lambda c: c["proxy-groups"][1].update(lazy=True),
            lambda c: c["proxy-groups"][1].update(interval=300),
            lambda c: c["proxy-groups"][1].update(timeout=1),
            lambda c: c["proxy-groups"][1].update(url="http://example.org"),
            lambda c: c["proxy-groups"][1].pop("max-failed-times"),
        ):
            cfg = copy.deepcopy(original)
            mutate(cfg)
            with self.assertRaises(ValueError):
                validate_groups(cfg)


def routing_subscription():
    cfg = subscription()
    cfg["rule-providers"] = {n: {
        "type": "http", "behavior": "domain", "format": "yaml",
        "url": f"https://cdn.jsdelivr.net/gh/Loyalsoldier/clash-rules@release/{n}.txt",
        "path": f"./ruleset/{n}.yaml", "interval": 86400,
    } for n in ("private", "direct", "proxy")}
    cfg["rules"] = [
        "IP-CIDR,127.0.0.0/8,DIRECT,no-resolve", "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
        "IP-CIDR,172.16.0.0/12,DIRECT,no-resolve", "IP-CIDR,192.168.0.0/16,DIRECT,no-resolve",
        "IP-CIDR,100.64.0.0/10,DIRECT,no-resolve", "IP-CIDR6,fe80::/10,DIRECT,no-resolve",
        "RULE-SET,private,DIRECT", "RULE-SET,direct,DIRECT", "RULE-SET,proxy,PROXY",
        "DOMAIN-SUFFIX,cn,DIRECT", "GEOIP,CN,DIRECT", "MATCH,PROXY",
    ]
    return cfg


class RoutingTests(unittest.TestCase):
    def test_correct_domain_providers(self):
        validate_routing(routing_subscription())

    def test_reject_wrong_behavior_format_order_and_site_workaround(self):
        for mutate in (
            lambda c: c["rule-providers"]["proxy"].update(behavior="classical"),
            lambda c: c["rule-providers"]["direct"].update(format="text"),
            lambda c: c["rule-providers"]["private"].update(path="./ruleset/proxy.yaml"),
            lambda c: c["rules"].insert(0, "GEOIP,CN,DIRECT"),
            lambda c: c["rules"].insert(8, "DOMAIN-SUFFIX,example.com,PROXY"),
            lambda c: c["rules"].insert(-1, "RULE-SET,missing,PROXY"),
            lambda c: c["rules"].__setitem__(-1, "MATCH,DIRECT"),
        ):
            cfg = routing_subscription()
            mutate(cfg)
            with self.assertRaises(ValueError):
                validate_routing(cfg)


if __name__ == "__main__":
    unittest.main()
