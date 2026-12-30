# Clash/Mihomo 代理组与分流验收

只适用于 Clash/Mihomo YAML 订阅；Shadowrocket 通用订阅不会自动获得这些代理组或规则。

## 代理组

Clash/Mihomo 订阅只生成两个组。在 `PROXY` 中可以手动指定节点，或选择 `AUTO`（fallback）。AUTO 优先使用可用的 Reality 节点，再按顺序尝试其他节点。排序依据是协议字段，同类节点保留订阅原顺序。仅启用一种协议也能使用。单节点没有备用线路。

AUTO 每 60 秒通过各节点请求一次 `https://www.gstatic.com/generate_204`，单次超时 5 秒，空闲时也检测。短时间内多次拨号失败还可触发额外检查（`max-failed-times: 5`）。探测会产生少量流量，目标站故障可能影响所有检测结果。切换影响新连接，已有长连接断开后仍需应用重连。

## 分流

顺序：私网 IP → private 域名直连 → direct 域名直连 → proxy 域名代理 → `.cn` 直连 → GEOIP CN 直连 → 上游其余规则 → MATCH PROXY。两份域名表如果重叠，direct 优先；不要未经核对改动顺序。

三个 provider 均为 `type: http`、`behavior: domain`、`format: yaml`，每 86400 秒更新，缓存路径互不相同。上游 `.txt` 文件实际包含 YAML payload，扩展名不代表格式。来源：[Loyalsoldier/clash-rules](https://github.com/Loyalsoldier/clash-rules)；格式：[Mihomo 文档](https://wiki.metacubex.one/config/rule-providers/)。本仓库只引用规则源，不复制完整域名数据库。

域名判断先于 GeoIP，避免国外域名因解析 IP 归属被误判为直连。不要添加 LinkedIn/Google 等单站点规则掩盖 provider 加载问题。第三方规则可能更新、下载失败或分类不符合预期，不能承诺所有网站永远正确。

## 三层验证

1. **订阅结构**：服务器 `verify-subscription.sh` 下载每账户 HTTPS 订阅，由 `clash_subscription.py` 验证 YAML、代理组、provider 定义及规则顺序。
2. **实际加载**：用户更新订阅后，在安装了 PyYAML 的本机运行：

   ```bash
   python3 scripts/verify-clash-runtime.py /path/to/running-config.yaml
   ```

   参数是客户端实际运行的 YAML，不是原始订阅或 deployment.yaml。脚本从文件读取本机 controller 地址与认证信息，不输出 secret、不强制 9090、不开放远程 controller。三个 provider 必须为 Domain/YamlRule、HTTP、非零条目。UI 显示 RuleSet 不等于已加载；数量不硬编码。

3. **连接命中**：在规则模式下，PROXY 选择 AUTO 或实际节点，再运行：

   ```bash
   python3 scripts/verify-clash-runtime.py /path/to/running-config.yaml --probe
   ```

   脚本检查下表中的分流样本，并通过本机代理下载 Google 图标样式与字体。按源端口核对本次连接的规则和出站，严格验证 TLS，检查 WOFF2 文件头与长度。测试会产生少量流量，保留现有配置和连接。最后打开网页确认图标显示。

| 样本 | 预期 |
|---|---|
| www.linkedin.com / www.google.com / github.com | RuleSet(proxy) → PROXY |
| www.baidu.com / www.bilibili.com | RuleSet(direct) → DIRECT |
| www.gov.cn | RuleSet(direct) → DIRECT，验证普通 .cn 直连 |
| fonts.googleapis.com / fonts.gstatic.com | RuleSet(proxy) → PROXY，样式和图标字体均下载成功 |
| example.com | MATCH → PROXY |

样本不会成为生产单站点规则。若 example.com 将来被收录，用 `--fallback-domain` 指定另一个未收录、国外且 HTTPS 可用的域名。失败时先区分 DNS、TLS、目标站点、节点可用性与分流错误，不自动修改服务器。

没有客户端或 controller 条件时，报告客户端验收 **PENDING**，不能用服务器 PASS 代替；不要为验收擅自安装客户端或扩大 controller 暴露范围。交付生成器默认将该项标为 PENDING，实测后 Agent 再在本地报告中记录结果及依据。

## 旧部署与回滚

保留 `clash-cn-rules.patch` 基础补丁，之后增量应用 `clash-domain-rules.patch`。按标准流程上传新 scripts/patches，运行 `apply-patches.sh`，按[部署指南 Phase 4](DEPLOYMENT_GUIDE.md#phase-4补丁与配置) 的步骤运行 `apply_configs` 使服务器路由生效。健康检查和订阅检查通过后，更新客户端订阅，确认 AUTO 显示为 fallback。若客户端有本机覆写脚本，核对实际生效的代理组。新规则使用独立标记；已有标记但内容不符时停止，不能静默跳过。

多个补丁修改同一模板时只备份本次运行前的原件；每次备份目录独立，同秒重跑也不混用。未知手工模板冲突时停止，不覆盖整份模板。回滚方式见 patches/README.md。

旧 Hiddify blocked/tmpblocked/open 本次未修改。若下载 404，单独核对上游路由和用途；三个域名 provider 通过不表示全部上游 provider 都正常。

## 开发验证

静态检查包含结构和错误输入回归；固定上游补丁测试覆盖完整安装、旧基础补丁升级、幂等重跑、同秒备份隔离、失败回滚和 Jinja 渲染。
可用已安装的 Mihomo 运行隔离解析测试，不访问真实订阅、不修改正在运行的客户端：

```bash
MIHOMO_BIN=/path/to/mihomo python3 -m unittest discover -s tests -p test_mihomo_rules.py -v
```

该测试使用合成域名 payload，验证 classical 加载 0 条而 domain 正常加载。没有 MIHOMO_BIN 时明确显示 skipped；常规 CI 的模板及配置测试仍执行。隔离解析测试不能代替实际网络验收。
