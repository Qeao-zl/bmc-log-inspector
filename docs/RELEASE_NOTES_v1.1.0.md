## 主要更新

### 修复 BMC 地址 / 序列号识别

- BMC 地址改为从采集包内 `NetConfig/net_info.txt` 读取，优先 Dedicated 管理网口，忽略 Backup IP 和 PCIE 网口地址。
- 序列号改为从 FRU `fruinfo.txt` 的 `Product Serial Number` 读取，并修复旧版回退逻辑实际匹配不到包内 `dump_info_<SN>.tar.gz` 的问题。
- 采集包改名、移动或放在无 IP 目录下，仍可正确识别设备身份。
- 界面、CSV、HTML 报告增加型号、厂商，并标注 BMC 地址与序列号来源。

### 检查规则与报告

- 电压 `out of range` 记录单独识别为“电压越限”，不再归入普通 ERROR。
- 采集时间优先使用采集包文件名时间；BMC 时钟与采集平台相差 10 分钟以上时给出提示。
- 历史记录中存在内存不可纠正错误（UCE）的设备，即使不在近期窗口内也标记“需复核”。
- 仅处理带时间戳的事件行，避免 `IERRCODE` 等续行被重复计为告警。
- HTML 报告增加结论汇总和逐台历史记录；CSV 增加型号、厂商、时间依据。

## 验证结果

- 15 项单元测试全部通过（Python 3.11 / 3.12）。
- 76 台真实 LogCollect 采集包回归：识别 76/76 台，解析失败 0；BMC 地址全部取自 BMC 网口配置，序列号全部取自 FRU。
- 结论分布：未见当前异常 66 台、需复核 7 台、数据缺项 3 台（采集时关机）。
- 采集包改名并移出 IP 目录后，BMC 地址、序列号、型号识别正确。
- Windows CI（Python 3.11 / 3.12）通过。

## 下载与使用

- 附件：`ServerLogInspector_v1.1_portable.zip`
- SHA-256：`711E73D873800E1213836BCD4B3BF4C5E02BDA6AA0924A84BD591EBB9C0B6C22`
- 解压后运行 `ServerLogInspector\ServerLogInspector.exe`，无需安装 Python，无需管理员权限。
- 选择包含 `LogCollect_*` 文件夹的目录，或直接多选采集包；导出 HTML/CSV/JSON。

## 说明

- 适配 PowerLeader PR210K/PR210KI 的 LogCollect 目录结构，不宣称通用支持所有厂商。
- 全程离线：不连接 BMC、不上传日志、不执行日志中的命令。
- 未提供单文件 EXE：部分终端安全策略会拦截其自解压，便携版无需解压临时文件。
- 完整功能、构建方式、兼容性与限制见仓库 [README](https://github.com/Qeao-zl/bmc-log-inspector#readme)、[CHANGELOG](https://github.com/Qeao-zl/bmc-log-inspector/blob/main/CHANGELOG.md) 与 [验证记录](https://github.com/Qeao-zl/bmc-log-inspector/blob/main/docs/VERIFICATION.md)。
