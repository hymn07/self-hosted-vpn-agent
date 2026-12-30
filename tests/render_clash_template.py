"""Render the patched upstream Jinja template with synthetic deployment data."""
import ast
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


def load_clash_helpers(path):
    # Run the patched upstream functions, replacing only the database and conversion.
    source = Path(path).parents[3] / "hutils/proxy/clash.py"
    tree = ast.parse(source.read_text())
    tree.body = [fn for fn in tree.body if isinstance(fn, ast.FunctionDef)
                 and fn.name in {"get_clash_config_names", "get_all_clash_configs"}]
    proxy = SimpleNamespace(get_valid_proxies=lambda domains: domains)
    namespace = dict(Domain=object, yaml=yaml, to_clash=lambda info, _: info,
                     hutils=SimpleNamespace(proxy=proxy))
    exec(compile(tree, str(source), "exec"), namespace)
    return SimpleNamespace(**namespace)


def check_template(path):
    clash = load_clash_helpers(path)
    template = jinja2.Environment(undefined=jinja2.StrictUndefined).from_string(Path(path).read_text())
    for names in (["Example Reality"], ["HY2 A", "HY2 B"], ["Region: 节点", "Other", "Third", "Fourth"]):
        for country in ("UN", "zh"):
            values = {"country": country, "telegram_fakedomain": "example.org", "proxy_path": "example", "utls": "chrome"}
            nodes = [{"name": n, "type": "hysteria2"} for n in names]
            if len(names) == 1 or len(names) > 2:
                for node in nodes[1::2] or nodes:
                    node.update({"type": "vless", "reality-opts": {"public-key": "example"}})
            nodes.append({"name": "unsupported", "msg": "skipped"})
            output = template.render(typ="all", meta_or_normal="meta", domain="vpn.example.com",
                domains=nodes, direct_host="vpn.example.com", external_ip="192.0.2.1", user=SimpleNamespace(uuid="example"),
                mode="all", hash="example", phttp=80, ptls=443, port=443, hconfigs=values, hconfig=values.get,
                ConfigEnum=Enum(), link_maker=SimpleNamespace(clash=clash))
            validate_groups(yaml.safe_load(output))
            validate_routing(yaml.safe_load(output))
    print("动态节点与代理组模板渲染验证通过")


if __name__ == "__main__":
    check_template(sys.argv[1])
