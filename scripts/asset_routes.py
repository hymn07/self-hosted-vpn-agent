#!/usr/bin/env python3
"""Generate a local Manager template diff and check the rendered asset routes."""

import argparse
import difflib
import hashlib
import json
from pathlib import Path

# Hiddify-Manager v12.3.3, commit 736aae99a68aab63568c515147a871d2723f18c7.
TEMPLATES = {
    "xray": "b7a11517b33f5c3b5fc4e4996dcbc00cebbc7e1c44ea2ec1552df9f218602611",
    "singbox": "3fbfc03ec6fd30a1a6e6487f137575834963b6f3eea8a7384417c8b09c55cdc3",
}
FONT_HOSTS = ["fonts.googleapis.com", "fontfiles.googleapis.com"]
XRAY_DOMAINS = ["domain:gstatic.com", *("full:" + host for host in FONT_HOSTS)]
RULES = {
    "xray": [
        {"type": "field", "domain": XRAY_DOMAINS, "ip": ["geoip:private"], "outboundTag": "blackhole"},
        {"type": "field", "domain": XRAY_DOMAINS, "outboundTag": "freedom"},
    ],
    "singbox": [
        {"action": "reject", "ip_is_private": True},
        {"action": "reject", "rule_set": ["geoip-cn"]},
        {"action": "route", "outbound": "freedom", "domain_suffix": ["gstatic.com"]},
        {"action": "route", "outbound": "freedom", "domain": FONT_HOSTS},
    ],
}


def template_diff(root, engine):
    relative = f"{engine}/configs/03_routing.json.j2"
    source = (root / relative).read_text(encoding="utf-8")
    block = (
        "        {% if hconfigs['country'] == 'UN' and hconfigs['warp_mode'] == 'disable' %}\n"
        + "".join(f"        {json.dumps(rule)},\n" for rule in RULES[engine])
        + "        {% endif %}\n"
    )
    original = source.replace(block, "", 1)
    if hashlib.sha256(original.encode()).hexdigest() != TEMPLATES[engine]:
        raise ValueError(f"{engine} 路由模板与已验证版本不符，请保留现有配置并检查差异")
    if engine == "xray":
        # Find the field containing the first region-domain match, after the IP filter.
        offset = original.rindex("        {\n", 0, original.index('"geosite:cn"'))
    else:
        offset = original.index("        {% if hconfigs['block_iran_sites'] %}")
    patched = original[:offset] + block + original[offset:]
    if source == patched:
        return ""
    if source != original:
        raise ValueError(f"{engine} 静态资源规则位置异常")
    return "".join(difflib.unified_diff(
        source.splitlines(True), patched.splitlines(True), f"a/{relative}", f"b/{relative}"
    ))


def verify_rendered(engine, data):
    rules = data["routing" if engine == "xray" else "route"]["rules"]
    expected = RULES[engine]
    start = rules.index(expected[0])
    end = start + len(expected)
    if rules[start:end] != expected:
        raise ValueError("静态资源路由不完整")
    if engine == "xray":
        if not any("geoip:cn" in r.get("ip", []) and r.get("outboundTag") == "forbidden_sites"
                   for r in rules[:start]):
            raise ValueError("地区 IP 限制缺失")
        blocked = [i for i, r in enumerate(rules) if "geosite:cn" in r.get("domain", [])]
    else:
        blocked = [i for i, r in enumerate(rules) if "geosite-cn" in r.get("rule_set", [])]
    if not blocked or min(blocked) != end:
        raise ValueError("静态资源规则必须紧邻地区域名限制之前")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check", choices=TEMPLATES)
    args = parser.parse_args()
    if args.check:
        path = args.root / args.check / "configs/03_routing.json"
        try:
            verify_rendered(args.check, json.loads(path.read_text(encoding="utf-8")))
        except (OSError, KeyError, TypeError, AttributeError, ValueError):
            parser.error(f"{args.check} 实际路由不符合预期，请核查 country、WARP 和 apply_configs")
    else:
        try:
            patch = "".join(template_diff(args.root, engine) for engine in TEMPLATES)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(patch, end="")


if __name__ == "__main__":
    main()
