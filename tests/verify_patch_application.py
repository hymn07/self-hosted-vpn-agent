"""Exercise the real patch runner in a temporary fake Hiddify installation."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_case(upstream, fail_restart=False, legacy=False):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        site = base / "site-packages"
        shutil.copytree(Path(upstream) / "hiddifypanel", site / "hiddifypanel")
        if legacy:
            with (ROOT / "patches/clash-cn-rules.patch").open() as patch:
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
            for path, content in original.items():
                assert (site / path).read_bytes() == content, f"Rollback changed {path}"
        else:
            assert result.returncode == 0, result.stdout + result.stderr
            saved = list((base / "vpn-agent-backups").glob("*/hiddifypanel/panel/user/templates/clash_config.yml"))
            assert len(saved) == 1
            key = Path("hiddifypanel/panel/user/templates/clash_config.yml")
            assert saved[0].read_bytes() == original[key], "Original template backup overwritten"
            again = subprocess.run(command, env=env, capture_output=True, text=True)
            assert again.returncode == 0 and "0 applied" in again.stdout, again.stdout + again.stderr
            template = site / key
            broken = template.read_text().replace("behavior: domain", "behavior: classical", 1)
            template.write_text(broken)
            tampered = subprocess.run(command, env=env, capture_output=True, text=True)
            assert tampered.returncode != 0, "Tampered provider silently accepted"
            assert template.read_text() == broken, "Custom template unexpectedly overwritten"


if __name__ == "__main__":
    run_case(sys.argv[1])
    run_case(sys.argv[1], fail_restart=True)
    run_case(sys.argv[1], legacy=True)
    print("补丁应用、幂等重跑、原始备份与重启失败回滚验证通过")
