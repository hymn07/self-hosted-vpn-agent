"""Render the patched upstream Jinja template with synthetic deployment data."""
import sys
from pathlib import Path
from types import SimpleNamespace

import jinja2
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from clash_subscription import validate_groups, validate_routing


class Enum:
    def __getattr__(self, key):
        return key


def check_template(path):
    template = jinja2.Environment(undefined=jinja2.StrictUndefined).from_string(Path(path).read_text())
    for names in (["Example Reality"], ["HY2 A", "HY2 B"], ["Region: 节点", "Other", "Third", "Fourth"]):
        for country in ("UN", "zh"):
            values = {"country": country, "telegram_fakedomain": "example.org", "proxy_path": "example", "utls": "chrome"}
            clash = SimpleNamespace(
                get_clash_config_names=lambda *_: yaml.safe_dump(names, allow_unicode=True).strip(),
                get_all_clash_configs=lambda *_: yaml.safe_dump({"proxies": [{"name": n, "type": "vless"} for n in names]}, allow_unicode=True),
            )
            output = template.render(typ="all", meta_or_normal="meta", domain="vpn.example.com",
                domains=[], direct_host="vpn.example.com", external_ip="192.0.2.1", user=SimpleNamespace(uuid="example"),
                mode="all", hash="example", phttp=80, ptls=443, port=443, hconfigs=values, hconfig=values.get,
                ConfigEnum=Enum(), link_maker=SimpleNamespace(clash=clash))
            validate_groups(yaml.safe_load(output))
            validate_routing(yaml.safe_load(output))
    print("动态节点与代理组模板渲染验证通过")


if __name__ == "__main__":
    check_template(sys.argv[1])
