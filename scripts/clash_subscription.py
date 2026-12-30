#!/usr/bin/env python3
"""Validate generated Clash/Mihomo subscriptions without exposing credentials."""

import sys
from pathlib import Path

import yaml


def validate_groups(config):
    if not isinstance(config, dict):
        raise ValueError("Clash 配置根节点不是 mapping")
    proxies = config.get("proxies")
    if not isinstance(proxies, list) or not proxies:
        raise ValueError("Clash 配置缺少非空 proxies 列表")
    names = [p.get("name") if isinstance(p, dict) else None for p in proxies]
    if any(not isinstance(n, str) or not n for n in names):
        raise ValueError("节点名称必须是非空字符串")
    if len(set(names)) != len(names) or set(names) & {"PROXY", "AUTO", "DIRECT", "REJECT"}:
        raise ValueError("节点名称重复或与代理组/内置策略冲突")
    groups = config.get("proxy-groups")
    if not isinstance(groups, list) or len(groups) != 2:
        raise ValueError("订阅必须仅含 PROXY 和 AUTO 两个代理组")
    if any(not isinstance(g, dict) for g in groups):
        raise ValueError("代理组必须是 mapping")
    by_name = {g.get("name"): g for g in groups if isinstance(g.get("name"), str)}
    if set(by_name) != {"PROXY", "AUTO"}:
        raise ValueError("代理组名称必须为 PROXY 和 AUTO")
    select, auto = by_name["PROXY"], by_name["AUTO"]
    if select.get("type") != "select" or select.get("proxies") != ["AUTO", *names]:
        raise ValueError("PROXY 应可选择 AUTO 和全部实际节点")
    ordered = sorted(proxies, key=lambda proxy: "reality-opts" not in proxy)
    if auto.get("type") != "fallback" or auto.get("proxies") != [p["name"] for p in ordered]:
        raise ValueError("AUTO 应优先选择 Reality，按顺序回退到其他实际节点")
    if (auto.get("url") != "https://www.gstatic.com/generate_204" or auto.get("interval") != 60
            or auto.get("timeout") != 5000 or auto.get("max-failed-times") != 5
            or auto.get("lazy") is not False or "tolerance" in auto):
        raise ValueError("AUTO 检测参数不符合订阅模板")
    if not isinstance(config.get("rules"), list) or not config["rules"]:
        raise ValueError("Clash 配置缺少非空 rules 列表")


def main():
    try:
        config = yaml.safe_load(Path(sys.argv[1]).read_text(encoding="utf-8"))
        validate_groups(config)
        validate_routing(config)
    except (OSError, ValueError, yaml.YAMLError, IndexError):
        # YAML exceptions can include source lines containing subscription credentials.
        print("[FAIL] Clash/Mihomo YAML、代理组或域名规则集无效", file=sys.stderr)
        return 1
    print("[PASS] Clash/Mihomo YAML、动态代理组与域名规则集有效（尚非客户端运行时验证）")
    return 0


def validate_routing(config):
    providers = config.get("rule-providers")
    if not isinstance(providers, dict):
        raise ValueError("缺少 rule-providers")
    for name in ("private", "direct", "proxy"):
        p = providers.get(name)
        expected = {
            "type": "http", "behavior": "domain", "format": "yaml",
            "url": f"https://cdn.jsdelivr.net/gh/Loyalsoldier/clash-rules@release/{name}.txt",
            "path": f"./ruleset/{name}.yaml", "interval": 86400,
        }
        if not isinstance(p, dict) or any(p.get(k) != v for k, v in expected.items()):
            raise ValueError("域名规则集类型、格式、来源或缓存配置错误")
    prefix = [
        "IP-CIDR,127.0.0.0/8,DIRECT,no-resolve",
        "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
        "IP-CIDR,172.16.0.0/12,DIRECT,no-resolve",
        "IP-CIDR,192.168.0.0/16,DIRECT,no-resolve",
        "IP-CIDR,100.64.0.0/10,DIRECT,no-resolve",
        "IP-CIDR6,fe80::/10,DIRECT,no-resolve",
        "RULE-SET,private,DIRECT", "RULE-SET,direct,DIRECT", "RULE-SET,proxy,PROXY",
        "DOMAIN-SUFFIX,cn,DIRECT", "GEOIP,CN,DIRECT",
    ]
    rules = config.get("rules")
    if not isinstance(rules, list) or rules[:len(prefix)] != prefix or rules[-1:] != ["MATCH,PROXY"]:
        raise ValueError("规则顺序错误或缺少 MATCH,PROXY")
    if any(not isinstance(r, str) for r in rules):
        raise ValueError("规则必须是字符串")
    if any(r.startswith(("DOMAIN,", "DOMAIN-SUFFIX,", "DOMAIN-KEYWORD,"))
           and r.endswith(",PROXY") for r in rules):
        raise ValueError("禁止以单站点代理规则代替通用规则集")
    for rule in rules:
        parts = rule.split(",")
        if parts[0] == "RULE-SET" and (len(parts) < 3 or parts[1] not in providers):
            raise ValueError("RULE-SET 引用了未定义的 provider")


if __name__ == "__main__":
    raise SystemExit(main())
