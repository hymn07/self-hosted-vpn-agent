# HiddifyPanel v12.3.3 补丁

这些补丁只针对上游 tag `v12.3.3`、commit `cf2e60de038c7d658d2bf4b2d84c7b433e3c918d` 验证。升级后不得直接重用。

## 唯一支持的应用方式

```bash
sudo bash /opt/vpn-deploy/scripts/apply-patches.sh \
  /opt/vpn-deploy/deployment.yaml
```

应用器会：

- 同时校验 Hiddify 版本文件和实际安装的 `hiddifypanel` Python 包版本；
- 从 Hiddify 配置动态读取节点前缀和订阅名；
- 检查每个目标文件；
- 先运行 `patch --dry-run`；
- 将所有目标备份到 `/opt/hiddify-manager/vpn-agent-backups/<timestamp>/`；
- 任何 patch 失败时停止，并恢复该 patch 涉及的文件；
- 对已确认存在兼容缺口的 v12.3.3 应用 AdminUser 补丁。

不要直接修改已安装的 site-packages；需要调整行为时先更新 patch 并重新跑上游兼容测试。

## 清单

| Patch | 作用 |
|---|---|
| `hiddify-12.3.3-adminuser.patch` | 修复特定 AdminUser AttributeError 导致的面板 500 |
| `friendly-node-names.patch` | 使用配置的通用前缀生成 Reality/Hysteria2 节点名 |
| `clash-cn-rules.patch` | 为 Mihomo/Clash 订阅加入私网与中国 IP 直连规则 |
| `clash-domain-rules.patch` | 在 cn 基础补丁之后加入 domain/yaml 远程域名规则集，先于 GeoIP 匹配 |
| `clash-proxy-groups.patch` | 简化为 PROXY 手动选择与 AUTO 延迟测试；节点列表动态生成 |
| `clash-stable-fallback.patch` | 从旧版代理组增量升级到按协议排序的 HTTPS 故障切换 |
| `subscription-customization.patch` | 使用配置的订阅名，并建议客户端每 24 小时更新 |

## Manager 路由模板

`scripts/asset_routes.py` 对照 [Hiddify-Manager v12.3.3](https://github.com/hiddify/Hiddify-Manager/tree/736aae99a68aab63568c515147a871d2723f18c7) 的两份模板校验 SHA-256，在服务器本地生成临时差异文件。应用器统一试应用、备份及恢复。仓库不分发 Manager 模板。重新运行 `apply_configs` 后，健康检查会核对 Xray 和 Sing-box 已启用协议对应的实际规则与顺序。

## 回滚

域名规则使用独立标记增量安装；不要因旧模板含“国内直连规则”就跳过新规则集。未知手工模板冲突、或已有域名标记但内容不符时停止，不直接覆盖。每次备份目录带唯一后缀，避免同秒重跑混用备份。

应用日志会显示备份目录。经用户确认后，先停面板。将本次备份的 `hiddifypanel/` 恢复到虚拟环境的 site-packages，将 `xray/` 和 `singbox/` 恢复到 Manager 根目录下的对应位置。重新启动面板。如果已经生成过新路由，重新运行 `apply_configs`，再用与恢复版本匹配的检查脚本验证。保留其他备份。

## 许可证与来源

Patch 包含 HiddifyPanel 源码上下文，按上游 CC BY-NC-SA 4.0 分发，而不是根目录 MIT。每个文件头记录 SPDX 标识、上游仓库、tag 和 commit；完整声明见根目录 `THIRD_PARTY_NOTICES.md`。
