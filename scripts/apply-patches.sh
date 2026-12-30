#!/bin/bash
# 在 Hiddify 服务器上执行。所有参数从已确认的 deployment.yaml 读取。
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PATCH_DIR="$(cd "$SCRIPT_DIR/../patches" && pwd)"
CONFIG_FILE="${1:-/opt/vpn-deploy/deployment.yaml}"
HIDDIFY_ROOT="${HIDDIFY_ROOT:-/opt/hiddify-manager}"
SITE_PACKAGES="${SITE_PACKAGES:-$HIDDIFY_ROOT/.venv313/lib/python3.13/site-packages}"
PYTHON_BIN="${HIDDIFY_PYTHON:-$HIDDIFY_ROOT/.venv313/bin/python}"
CONFIG_TOOL="$SCRIPT_DIR/deployment_config.py"
PASS=0

fail() {
  echo "[FAIL] $*" >&2
  exit 1
}

[ -x "$PYTHON_BIN" ] || fail "找不到 Hiddify Python: $PYTHON_BIN"
[ -f "$CONFIG_FILE" ] || fail "找不到部署配置: $CONFIG_FILE"
[ -f "$CONFIG_TOOL" ] || fail "找不到配置解析器: $CONFIG_TOOL"
"$PYTHON_BIN" "$CONFIG_TOOL" validate "$CONFIG_FILE" >/dev/null || exit 1
EXPECTED_VERSION="$("$PYTHON_BIN" "$CONFIG_TOOL" get "$CONFIG_FILE" hiddify.version)"

VERSION=""
if [ -f "$HIDDIFY_ROOT/VERSION" ]; then
  IFS= read -r VERSION <"$HIDDIFY_ROOT/VERSION"
fi
[ "$VERSION" = "$EXPECTED_VERSION" ] ||
  fail "Hiddify 版本文件为 ${VERSION:-未知}，期望 $EXPECTED_VERSION"
if ! PACKAGE_VERSION="$("$PYTHON_BIN" - <<'PY'
from importlib.metadata import version

print(version("hiddifypanel"))
PY
)"; then
  fail "无法读取实际安装的 hiddifypanel Python 包版本"
fi
[ "$PACKAGE_VERSION" = "$EXPECTED_VERSION" ] ||
  fail "实际 hiddifypanel Python 包版本为 $PACKAGE_VERSION，期望 $EXPECTED_VERSION；停止应用补丁"
echo "Hiddify 版本文件与 Python 包一致: $EXPECTED_VERSION"

WORK_DIR="$(mktemp -d)" || fail "无法创建临时目录"
BACKUP_ROOT="$HIDDIFY_ROOT/vpn-agent-backups"
mkdir -p "$BACKUP_ROOT" || fail "无法创建备份根目录"
BACKUP_DIR="$(mktemp -d "$BACKUP_ROOT/$(date +%Y%m%d-%H%M%S)-XXXXXX")" || fail "无法创建独立备份目录"
RESTART_ATTEMPTED=false
cleanup() {
  if [ "$?" -ne 0 ]; then
    rollback_all || echo "[FAIL] 恢复不完整，请检查 $BACKUP_DIR" >&2
    if [ "$RESTART_ATTEMPTED" = true ]; then
      systemctl restart hiddify-panel || echo "[FAIL] 恢复后面板重启失败" >&2
    fi
  fi
  rm -rf "$WORK_DIR"
}

rollback_all() {
  local backup_file relative_file destination rc=0
  [ -d "$BACKUP_DIR" ] || return 0
  while IFS= read -r -d '' backup_file; do
    relative_file="${backup_file#"$BACKUP_DIR/"}"
    case "$relative_file" in
      xray/*|singbox/*) destination="$HIDDIFY_ROOT" ;;
      *) destination="$SITE_PACKAGES" ;;
    esac
    cp -p "$backup_file" "$destination/$relative_file" || rc=1
  done < <(find "$BACKUP_DIR" -type f -print0)
  return "$rc"
}

need_patch() {
  local relative_file="$1" marker="$2"
  ! grep -q "$marker" "$SITE_PACKAGES/$relative_file" 2>/dev/null
}

apply_one() {
  local patch_name="$1" patch_file="${2:-$PATCH_DIR/$1}" target_root="${3:-$SITE_PACKAGES}"
  local targets_file="$WORK_DIR/$1.targets"
  local relative_file backup_file
  echo "--- 应用 $patch_name ---"
  [ -f "$patch_file" ] || fail "缺少 patch: $patch_file"

  sed -n 's|^--- a/\([^[:space:]]*\).*|\1|p' "$patch_file" > "$targets_file"
  [ -s "$targets_file" ] || fail "$patch_name 没有目标文件"
  while IFS= read -r relative_file; do
    [ -f "$target_root/$relative_file" ] || fail "$patch_name 目标不存在: $relative_file"
  done < "$targets_file"

  if ! (cd "$target_root" && patch --batch --forward --fuzz=0 -p1 --dry-run < "$patch_file") >"$WORK_DIR/dry-run.log" 2>&1; then
    tail -10 "$WORK_DIR/dry-run.log" >&2
    fail "$patch_name dry-run 失败；停止，不继续应用其他补丁"
  fi

  while IFS= read -r relative_file; do
    backup_file="$BACKUP_DIR/$relative_file"
    mkdir -p "$(dirname "$backup_file")" || fail "无法创建备份目录"
    # 多个补丁会修改同一模板，只保存本次运行前的原始文件。
    if [ ! -f "$backup_file" ]; then
      if ! cp -p "$target_root/$relative_file" "$WORK_DIR/saved" ||
        ! mv "$WORK_DIR/saved" "$backup_file"; then
        fail "备份失败: $relative_file"
      fi
    fi
  done < "$targets_file"

  if ! (cd "$target_root" && patch --batch --forward --fuzz=0 -p1 < "$patch_file") >"$WORK_DIR/apply.log" 2>&1; then
    tail -10 "$WORK_DIR/apply.log" >&2
    fail "$patch_name 应用失败"
  fi
  PASS=$((PASS + 1))
  echo "[PASS] $patch_name"
}

trap cleanup EXIT
echo "备份目录: $BACKUP_DIR"
ASSET_PATCH="$WORK_DIR/manager-assets.patch"
"$PYTHON_BIN" "$SCRIPT_DIR/asset_routes.py" "$HIDDIFY_ROOT" >"$ASSET_PATCH" ||
  fail "Manager 路由模板未通过校验，未修改任何文件"

if need_patch "hiddifypanel/models/admin.py" "兼容 User 接口"; then
  apply_one "hiddify-12.3.3-adminuser.patch"
else
  echo "[SKIP] AdminUser 补丁已存在"
fi

if need_patch "hiddifypanel/hutils/proxy/shared.py" "自定义节点名"; then
  apply_one "friendly-node-names.patch"
else
  echo "[SKIP] 节点命名补丁已存在"
fi

if need_patch "hiddifypanel/panel/user/templates/clash_config.yml" "vpn-agent: simple-groups-v1"; then
  apply_one "clash-proxy-groups.patch"
else
  echo "[SKIP] 简化代理组补丁已存在"
fi

if need_patch "hiddifypanel/panel/user/templates/clash_config.yml" "国内直连规则"; then
  apply_one "clash-cn-rules.patch"
else
  echo "[SKIP] 国内直连补丁已存在"
fi

if need_patch "hiddifypanel/panel/user/templates/clash_config.yml" "vpn-agent: domain-rules-v1"; then
  apply_one "clash-domain-rules.patch"
else
  # 有标记但被手工改坏（例如 domain 改回 classical）时不能静默跳过。
  if ! (cd "$SITE_PACKAGES" && patch --batch --fuzz=0 -R -p1 --dry-run \
    < "$PATCH_DIR/clash-domain-rules.patch") >"$WORK_DIR/domain-check.log" 2>&1; then
    fail "域名规则补丁标记存在但内容不匹配；保留自定义模板并人工核对"
  fi
  echo "[SKIP] 域名规则集补丁已存在且内容匹配"
fi

if need_patch "hiddifypanel/panel/user/user.py" "自定义订阅名"; then
  apply_one "subscription-customization.patch"
else
  echo "[SKIP] 订阅自定义补丁已存在"
fi

if need_patch "hiddifypanel/panel/user/templates/clash_config.yml" "vpn-agent: stable-fallback-v1"; then
  apply_one "clash-stable-fallback.patch"
elif ! (cd "$SITE_PACKAGES" && patch --batch --fuzz=0 -R -p1 --dry-run \
    < "$PATCH_DIR/clash-stable-fallback.patch") >"$WORK_DIR/fallback-check.log" 2>&1; then
  fail "AUTO 补丁标记存在但模板或节点排序代码不匹配"
fi

if [ -s "$ASSET_PATCH" ]; then
  apply_one "manager-assets.patch" "$ASSET_PATCH" "$HIDDIFY_ROOT"
  echo "请按部署指南运行 apply_configs 生成实际路由"
fi

if [ "$PASS" -gt 0 ]; then
  RESTART_ATTEMPTED=true
  if ! systemctl restart hiddify-panel; then
    fail "hiddify-panel 重启失败"
  fi
  sleep 4
fi
echo "Patches 就绪: $PASS applied"
