# Changelog

All notable changes to this project are documented in this file.

## [1.1.0] - 2026-11-23

### Fixed

- BMC 地址改为从采集包内 `NetConfig/net_info.txt` 读取，优先 Dedicated 管理网口；不再依赖压缩包所在路径，改名、移动或放在网络共享目录后仍能正确识别。
- 序列号改为从 FRU `fruinfo.txt` 的 `Product Serial Number` 读取；修复旧版回退逻辑在日志文本中查找内层包名、实际永远匹配不到的问题。
- 电压 `out of range` 记录不再被归入普通 ERROR，可单独识别为电压越限。
- 仅处理带时间戳的事件行，避免 `IERRCODE` 等续行被重复计为告警。
- 目录扫描支持改名后的采集包，并跳过工具自身测试目录。

### Added

- 识别型号、厂商，界面与导出结果中显示身份来源。
- 采集时间优先使用采集包文件名时间，BMC 时钟偏差超过 10 分钟时给出提示。
- 历史记录存在内存不可纠正错误（UCE）时，即使不在近期窗口内也标记“需复核”。
- HTML 报告增加结论汇总与逐台历史记录；CSV 增加型号、厂商、时间依据。
- 新增 15 项单元测试，覆盖身份识别、时间换算、告警分类、去重和导出转义。

## [1.0.0] - 2026-11-23

### Added

- 首版：LogCollect 采集包解析、设备列表、RAID/SMART/传感器检查、HTML/CSV/JSON 导出、告警规则配置。
