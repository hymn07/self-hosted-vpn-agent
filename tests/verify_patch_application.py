"""Exercise the real patch runner in a temporary fake Hiddify installation."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import jinja2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from asset_routes import verify_rendered


def render_routes(path, country="UN", warp="disable"):
    template = jinja2.Environment(undefined=jinja2.StrictUndefined).from_string(path.read_text())
    data = template.render(hconfigs={"country": country, "warp_mode": warp, "block_iran_sites": True},
                           exec=lambda *_: "")
    # Manager allows JSON comments and trailing commas. Never run template shell commands.
    data = re.sub(r"(?m)^\s*//.*$|\{ *//[^\n]*", lambda m: "{" if m[0].startswith("{") else "", data)
    return json.loads(re.sub(r",\s*([}\]])", r"\1", data))


def check_assets(base, originals, manager):
    for engine, path in originals.items():
        installed = base / path
        data = render_routes(installed)
        verify_rendered(engine, data)
        for country, warp in (("zh", "disable"), ("UN", "all"), ("UN", "partial")):
            assert render_routes(installed, country, warp) == render_routes(manager / path, country, warp)
        rules = data["routing" if engine == "xray" else "route"]["rules"]
        assert "fonts.googleapis.com" in str(rules) and "gstatic.com" in str(rules)
        assert "google.com" not in str(rules)
        rules.reverse()
        try:
            verify_rendered(engine, data)
        except ValueError:
            pass
        else:
            raise AssertionError("Reordered routes accepted")



def run_case(upstream, manager, fail_restart=False, legacy=False):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        routes = {e: Path(e, "configs/03_routing.json.j2") for e in ("xray", "singbox")}
        for path in routes.values():
            (base / path.parent).mkdir(parents=True)
            shutil.copy2(manager / path, base / path)
        site = base / "site-packages"
        shutil.copytree(Path(upstream) / "hiddifypanel", site / "hiddifypanel")
        if legacy:
            for name in ("clash-cn-rules", "clash-proxy-groups", "clash-domain-rules"):
                with (ROOT / "patches" / (name + ".patch")).open() as patch:
                    subprocess.run(["patch", "--quiet", "-p1"], cwd=site, stdin=patch, check=True)
        metadata = site / "hiddifypanel-12.3.3.dist-info"
        metadata.mkdir()
        (metadata / "METADATA").write_text("Metadata-Version: 2.1\nName: hiddifypanel\nVersion: 12.3.3\n")
        (base / "VERSION").write_text("12.3.3\n")
        fakebin = base / "bin"
        fakebin.mkdir()
        for name, code in (("systemctl", "exit 1" if fail_restart else "exit 0"),
                           ("sleep", "exit 0"), ("date", "echo 20000101-000000")):
            tool = fakebin / name
            tool.write_text("#!/bin/sh\n" + code + "\n")
            tool.chmod(0o755)
        original = {p.relative_to(site): p.read_bytes() for p in site.rglob("*") if p.is_file()}
        env = dict(os.environ, HIDDIFY_ROOT=str(base), SITE_PACKAGES=str(site),
                   HIDDIFY_PYTHON=sys.executable, PYTHONPATH=str(site), PATH=str(fakebin) + os.pathsep + os.environ["PATH"])
        command = ["bash", str(ROOT / "scripts/apply-patches.sh"), str(ROOT / "config/deployment.example.yaml")]
        result = subprocess.run(command, env=env, capture_output=True, text=True)
        if fail_restart:
            assert result.returncode != 0, result.stdout
            assert "重启失败" in result.stderr, result.stderr
            for path in routes.values():
                assert (base / path).read_bytes() == (manager / path).read_bytes()
            for path, content in original.items():
                assert (site / path).read_bytes() == content, f"Rollback changed {path}"
        else:
            assert result.returncode == 0, result.stdout + result.stderr
            check_assets(base, routes, manager)
            saved = list((base / "vpn-agent-backups").glob("*/hiddifypanel/panel/user/templates/clash_config.yml"))
            assert len(saved) == 1
            key = Path("hiddifypanel/panel/user/templates/clash_config.yml")
            assert saved[0].read_bytes() == original[key], "Original template backup overwritten"
            again = subprocess.run(command, env=env, capture_output=True, text=True)
            assert again.returncode == 0 and "0 applied" in again.stdout, again.stdout + again.stderr
            template = site / key
            clean = template.read_text()
            assert "stable-fallback-v1" in clean
            for file, broken in (
                (template, clean.replace("max-failed-times: 5", "max-failed-times: 3")),
                (base / routes["xray"], (base / routes["xray"]).read_text().replace("gstatic.com", "example.org")),
            ):
                old = file.read_text()
                file.write_text(broken)
                assert subprocess.run(command, env=env, capture_output=True).returncode != 0
                assert file.read_text() == broken
                file.write_text(old)
            broken = template.read_text().replace("behavior: domain", "behavior: classical", 1)
            template.write_text(broken)
            tampered = subprocess.run(command, env=env, capture_output=True, text=True)
            assert tampered.returncode != 0, "Tampered provider silently accepted"
            assert template.read_text() == broken, "Custom template unexpectedly overwritten"


if __name__ == "__main__":
    run_case(sys.argv[1], Path(sys.argv[2]))
    run_case(sys.argv[1], Path(sys.argv[2]), fail_restart=True)
    run_case(sys.argv[1], Path(sys.argv[2]), legacy=True)
    print("补丁应用、幂等重跑、原始备份与重启失败回滚验证通过")
