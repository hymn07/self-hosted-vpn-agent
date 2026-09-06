#!/usr/bin/env python3
"""Read a local Mihomo controller; optionally probe new test connections.

No configuration reload, provider update, or unrelated connection inspection output.
Controller credentials are read from the local running YAML, never command arguments.
"""
import argparse
import ipaddress
import json
import socket
import ssl
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

import yaml


def check_providers(providers):
    for name in ("private", "direct", "proxy"):
        p = providers.get(name, {})
        count = p.get("ruleCount")
        if (p.get("behavior") != "Domain" or p.get("format") != "YamlRule"
                or p.get("vehicleType") != "HTTP" or type(count) is not int or count <= 0):
            raise ValueError("域名 provider 未正确加载：" + name)
    return {n: providers[n]["ruleCount"] for n in ("private", "direct", "proxy")}


class Controller:
    def __init__(self, config):
        address = config.get("external-controller", "")
        parsed = urlsplit("http://" + address)
        if parsed.hostname != "localhost" and not ipaddress.ip_address(parsed.hostname).is_loopback:
            raise ValueError("只允许访问本机 loopback controller")
        if not parsed.port or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
            raise ValueError("controller 必须为本机 host:port")
        self.base = "http://" + address
        self.secret = config.get("secret", "")
        self.opener = build_opener(ProxyHandler({}))

    def get(self, path):
        req = Request(self.base + path, headers={"Authorization": "Bearer " + self.secret})
        with self.opener.open(req, timeout=10) as response:
            return json.load(response)


def probe(controller, port, host, expected_rule, expected_payload, outbound):
    sock = None
    try:
        sock = socket.create_connection(("127.0.0.1", port), timeout=15)
        source_port = sock.getsockname()[1]
        sock.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n".encode())
        header = b""
        while b"\r\n\r\n" not in header and len(header) < 8192:
            chunk = sock.recv(1)
            if not chunk:
                raise ValueError("代理提前关闭连接")
            header += chunk
        if b" 200 " not in header.split(b"\r\n")[0]:
            raise ValueError("CONNECT 失败")
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        matches = [c for c in controller.get("/connections")["connections"]
                   if c.get("metadata", {}).get("host") == host
                   and str(c["metadata"].get("sourcePort")) == str(source_port)]
        if not matches:
            raise ValueError("运行时未找到本次测试连接")
        c = matches[0]
        if c.get("rule") != expected_rule or c.get("rulePayload", "") != expected_payload or outbound not in c.get("chains", []):
            raise ValueError("实际规则或出站与预期不符")
        print(f"[PASS] {host}: {expected_rule}({expected_payload}) → {outbound}; TLS verified")
    finally:
        if sock is not None:
            sock.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime_config", help="本机 Mihomo 实际运行的 YAML 路径，不是服务器 deployment.yaml")
    parser.add_argument("--probe", action="store_true", help="经当前 mixed-port 建立七个新的 HTTPS 测试连接")
    parser.add_argument("--fallback-domain", default="example.com", help="用于 MATCH 测试的未收录且 HTTPS 可用域名")
    args = parser.parse_args()
    try:
        config = yaml.safe_load(Path(args.runtime_config).read_text(encoding="utf-8"))
        controller = Controller(config)
        counts = check_providers(controller.get("/providers/rules")["providers"])
        for name, count in counts.items():
            print(f"[PASS] {name}: Domain/YamlRule, {count} rules")
        if not args.probe:
            print("[PENDING] 仅验证规则加载；实际连接命中与网页体验尚未验收")
            return 0
        port = config.get("mixed-port")
        if type(port) is not int or not 0 < port < 65536:
            raise ValueError("运行配置缺少有效 mixed-port")
        host = args.fallback_domain
        if not host or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-" for ch in host):
            raise ValueError("fallback-domain 只能是域名，不能含路径或控制字符")
        cases = [(h, "RuleSet", "proxy", "PROXY") for h in ("www.linkedin.com", "www.google.com", "github.com")]
        cases += [(h, "RuleSet", "direct", "DIRECT") for h in ("www.baidu.com", "www.bilibili.com", "www.gov.cn")]
        cases.append((host, "Match", "", "PROXY"))
        failures = 0
        for case in cases:
            try:
                probe(controller, port, *case)
            except Exception:
                # Never print API responses, subscription secrets, or other browsing metadata.
                print(f"[FAIL] {case[0]}: 连接、TLS 或实际规则命中未通过", file=sys.stderr)
                failures += 1
        return 1 if failures else 0
    except Exception:
        print("[FAIL] 运行配置、controller 访问或规则集加载检查未通过；不要据此修改服务器", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
