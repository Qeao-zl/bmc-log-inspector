# bmc-log-inspector

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?logo=windows&logoColor=white)](#兼容性)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![CI](https://github.com/Qeao-zl/bmc-log-inspector/actions/workflows/ci.yml/badge.svg)](https://github.com/Qeao-zl/bmc-log-inspector/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Qeao-zl/bmc-log-inspector?display_name=tag)](https://github.com/Qeao-zl/bmc-log-inspector/releases/latest)

服务器 BMC 离线日志巡检工具。读取 LogCollect 采集包，识别设备身份，检查 RAID、硬盘 SMART、内存 CE/UCE、电源、风扇和温度，输出可交付的 HTML、XLSX、CSV 巡检结果。

适用于无法登录操作系统、只能拿到带外日志的故障排查和定期巡检场景。

> Offline BMC / LogCollect inspection for PowerLeader PR210K/PR210KI servers. No network access, no raw log-file extraction to disk, line-level evidence for every finding.

## 当前使用情况

- 便携包完整解压后直接双击 `ServerLogInspector.exe`，无需安装Python。保留同目录 `_internal` 文件夹，不要只复制EXE。
- 已有用户反馈：导出到C盘桌面时报 `WinError 5 拒绝访问`，改选其他盘的可写目录可正常导出。该错误表示目标目录写入被拒绝，不能据此判断整个C盘不受支持；具体权限或安全软件拦截原因尚未在该目录确认。
- 遇到该提示，重新点击“导出报告”，改选有写入权限的目录，例如 `D:\巡检报告`。失败时若生成了部分文件，不要作为完整报告使用。无需关闭安全防护，程序不要求管理员权限。
- 软件包同时附带 `README.txt`（记事本直接查看）和本README。当前程序仍未签名，签名申请尚未确认提交成功。

## 下载

**当前 GitHub Release：v1.4.18（Windows 10/11 64 位）**

- [下载 ServerLogInspector_v1.4.18.zip](https://github.com/Qeao-zl/bmc-log-inspector/releases/download/v1.4.18/ServerLogInspector_v1.4.18.zip)
- [下载 SHA256SUMS.txt](https://github.com/Qeao-zl/bmc-log-inspector/releases/download/v1.4.18/SHA256SUMS.txt) · [查看本版本发布说明](https://github.com/Qeao-zl/bmc-log-inspector/releases/tag/v1.4.18)

在下载目录打开 PowerShell，校验 ZIP：

```powershell
Get-FileHash -LiteralPath './ServerLogInspector_v1.4.18.zip' -Algorithm SHA256
```

将输出的哈希与同版本 `SHA256SUMS.txt` 核对。完整解压后运行 `ServerLogInspector.exe`，不要混用不同版本的 EXE 和 `_internal`。

v1.4.18 增加 H3C HDM SDS 的 NVMe 快照，区分不同 CPU 的同名内存槽，历史页及报告可查看已识别的 SDS SEL 原文，未识别的内部记录不会当成当前告警；支持多台 LogCollect 采集 ZIP 合包导入。

v1.4.17 修复更换内存后旧告警仍出现在概览的问题。可确认换件前的同槽位内存错误移至历史；换件后新错误照常提示。巡检概览和报告只列出有 BMC 日志依据的异常，不再报数据缺项或只占位的硬盘条目。完整变更见 [CHANGELOG.md](CHANGELOG.md)。

## 界面预览

以下为 v1.4.13 实际运行截图，使用模拟采集数据。

### 巡检概览
左侧按设备显示序列号、BMC 地址和状态；选中告警即可查看依据。

![巡检概览：DIMM A1 故障及日志依据](docs/screenshots/overview.webp)

### 设备资料
查看整机型号、序列号和硬件清单。示例中只有 DIMM A1 标红，其他在位内存和空槽分别显示。

![设备资料：整机信息及内存槽位](docs/screenshots/inventory.webp)

### 硬件详情
点击部件卡片，查看型号、序列号、额定速率和实际运行速率等信息。

![硬件详情：DIMM A1 弹窗](docs/screenshots/component-detail.webp)

### 日志原文
从告警或部件详情跳到采集包原文，并高亮对应行。

![日志原文：定位并高亮 DIMM A1 故障行](docs/screenshots/source-log.webp)

## Code signing policy

目前发布包未签名，正在准备 SignPath Foundation 免费签名申请，尚未获批。维护及签名审批负责人：Qeao-zl。工具不联网、不上传日志；签名服务仅接收公开源码构建的程序，不包含客户日志。对接步骤见 [签名申请与配置](docs/SIGNPATH_SETUP.md)。

## 功能

- **紧凑界面**：顶部保留两行操作栏，左侧设备列表、右侧告警和设备信息；告警表按部件列出问题，点击查看原文依据。设备型号、序列号和采集时间固定可见。

- **身份识别**：BMC 地址取自 BMC 网口配置，序列号取自 FRU；采集包改名、移动后仍可识别。
- **硬件状态**：活动告警、传感器、CPU、内存、RAID 控制器/逻辑盘/物理盘、电源、风扇。
- **硬盘健康**：RAID 物理盘状态、介质错误计数、SMART 重映射/不可纠正/待定扇区/CRC、累计通电时间。
- **内存错误**：可纠正错误（CE）超阈值、不可纠正错误（UCE）、BMC 内存故障预测。
- **事件分类**：维护日志按规则归类，区分近期事件与历史记录，明确恢复记录不计为故障。
- **报告导出**：HTML 巡检报告、XLSX 工作簿（整机、硬盘、内存）、CSV 明细、结构化 JSON，每条结论附文件名和行号。
- **导入进度**：查找文件时显示动态进度，解析时显示已完成数量、百分比、耗时与最近完成的采集包；停止后保留实际进度。
- **批量处理**：目录递归扫描，按序列号保留最新采集，进度可见、可随时停止。
- **完全离线**：不连接 BMC、不上传日志、不执行日志中的命令；单个日志文件 64 MB、单个采集包解压总量 2 GB 上限。

## 快速开始

### 使用发布包（Windows）

1. 按[下载](#下载)获取并校验 Windows ZIP（或按[构建](#构建)自行打包）。
2. 解压后运行 `ServerLogInspector\ServerLogInspector.exe`，无需安装 Python，无需管理员权限。
3. 选择包含 `LogCollect_*` 文件夹的目录，或直接多选采集包。含有多台 `Datacollect_*.zip` 的外层 ZIP 可直接导入；各服务器独立解析，不拿附带的旧报表当原始日志。
4. 左侧列表固定可见，默认先显示故障或警告设备。可点击列表、使用右侧服务器下拉框或上一台／下一台切换；支持搜索IP、序列号和型号。
5. 顶部数量是全批次统计，点击可筛选；右侧结论仅对应当前服务器，具体问题优先显示。
6. 点击“导出巡检报告”，选择输出目录。

### 从源码运行

要求 Windows 10/11 x64、Python 3.11+（含 tkinter），无第三方运行依赖。

```powershell
python app.py
```

运行测试：

```powershell
python -m unittest -v
```

## 输出

导出目录包含：

| 文件 | 内容 |
|---|---|
| `硬件巡检明细.xlsx` | 整机、硬盘、内存、服务器内存对应表及内存序列号补录；序列号、型号和 BMC 地址按文本写入 |
| `内存明细.csv` | 保留已有 CSV 工作流，含 DIMM 槽位、身份和来源 |
| `服务器巡检明细.csv` | 每台设备的型号、序列号、采集时间、结论、部件概要和检查事项 |
| `硬盘明细.csv` | 控制器、槽位、型号、容量、硬盘序列号、固件、状态、阵列、通电时间 |
| `硬件巡检报告.html` | 结论汇总、设备清单、逐台检查依据、历史记录，可直接打印为 PDF |
| `分析结果.json` | 完整结构化结果，便于二次处理 |

Excel/WPS 请打开 `硬件巡检明细.xlsx`。`00098541` 保留前导零，长编号不会显示为科学计数法。CSV 为 UTF-8 BOM，仍兼容程序读取；用 Excel 读取 CSV 时必须把编号列设为文本。

「服务器内存对应表」每列一台服务器，顶行为整机序列号，下方是各条内存序列号。「内存序列号补录」按服务器横排，每台一组三列（A:C、D:F、G:I……），整机序列号只放在各组第三列的第 1 行（C1、F1、I1……），不合并单元格。只填各组的第一列，第二列是日志原值，第三列自动拼接并同步到对应表。完整序列号不需要补录，留空前缀即可；不改原始内存明细。若要删除前两列，先复制第三列的结果并在原处「选择性粘贴 → 值」，再删除前两列；也可以直接把「服务器内存对应表」复制为值，得到每台服务器一列的清单。导出始终包含全部已解析设备，不受界面筛选影响。

## 身份识别

设备身份不依赖压缩包路径或文件名，优先从采集包内部读取。

### BMC 地址

1. `dump_info/AppDump/NetConfig/net_info.txt` 中的 `IP Address`；
2. 优先使用专用管理口，其次共享管理口；不将备用 IP、PCIe 地址或 `0.0.0.0` 当成管理地址；
3. 包内无网口配置时，回退到采集包所在目录名（仅接受完整的 IPv4 目录名）。

界面和导出结果会标注地址来源，便于与资产台账核对。

### 序列号与型号

整机身份从系统 FRU 的 `Product Serial Number`、`Product Name` 和 `Product Manufacturer` 读取。不会用电源等配件 FRU 补填整机型号。整机型号未提供时留空；序列号才可回退到包内 `dump_info_<SN>.tar.gz` 或采集包文件名，来源单独标注。

### 采集时间

优先使用采集包文件名中的时间戳；BMC 时钟与采集平台相差 10 分钟以上时，在 `time_basis` 中提示偏差，日志事件时间按 BMC 时区换算为北京时间。

## 检查项与结论

### 检查项

| 检查项 | 数据来源 | 判断依据 |
|---|---|---|
| 活动告警 | `current_event.txt` | 非 `System in health state` 即需检查 |
| CPU | `cpu_info` | 在位状态、型号、核心数 |
| 内存 | `mem_info` | DIMM 在位、容量、健康状态 |
| RAID | `RAID_Controller_Info.txt` | 控制器健康、BBU、逻辑盘状态、物理盘健康/固件状态 |
| 硬盘 SMART | `SMARTAttribute` | 重映射、不可纠正、待定扇区、CRC、通电时间、剩余寿命 |
| 电源 | `psu_info.txt` | 模块在位、额定功率、输入/输出电压 |
| 风扇 | `fan_info.txt` | 模块在位、转速；全 0 转标记为待确认 |
| 传感器 | `sensor_info.txt` | 温度、电压、风扇、功率阈值状态 |
| 事件日志 | `fdm_output`、`maintenance_log` | 按 `alarm_rules.json` 规则分类，区分近期/历史/恢复 |

### 结论分级

| 结论 | 含义 |
|---|---|
| 故障（红色） | 当前快照明确报告 Failed、Fault、Offline 等故障状态；不等于已定位需更换部件 |
| 警告（黄色） | 当前警告、越限或近期错误记录；近期记录不等于未恢复的活动故障 |
| 未见当前异常 | 已识别项目未发现当前异常 |

历史UCE记录单独保留，不自动升级成当前故障。BMC活动告警快照与近期日志记录分开展示。

近期窗口默认 7 天（采集前 7 天，不是打开软件当天），可在界面调整为 1–365 天。对于带换件记录的 LogCollect 采集包，工具核对同一槽位的换件时间、新序列号与当前内存清单。换件前的已识别内存事件仅在「历史记录」中显示；换件当时及之后的事件、BMC 活动告警和当前硬件异常仍按原规则提示。无法核对换件信息时，不自动降级。

## 告警规则

`alarm_rules.json` 与 EXE 同目录，按顺序匹配，首个命中生效：

```json
[
  {"name": "内存不可纠正错误", "pattern": "uncorrect(?:able)? error"},
  {"name": "内存可纠正错误超阈值", "pattern": "correctable error rate exceeded"},
  {"name": "内存故障预测", "pattern": "prediction result of the Memory\\("},
  {"name": "电压越限记录", "pattern": "(?:voltage|Volt).*?(?:out of range|exceed|threshold)"},
  {"name": "RAID或硬盘故障记录", "pattern": "RAID controller.*(?:failure|communication loss)|Physical drive.*(?:FAILED|FOREIGN|DEGRADED|UNCONFIGURED BAD)|smart attribute error"},
  {"name": "硬件告警记录", "pattern": "\\[(?:Minor|Major|Critical) Warning\\]|\\b(?:ERROR|CRITICAL|FATAL)\\b"}
]
```

规则只负责事件归类，不替代活动告警和部件快照判断。文件缺失时使用内置默认规则；正则错误会在解析时明确报错，不会静默跳过。规则从本地文件加载，不从日志内容加载。

## 命令行

```powershell
ServerLogInspector.exe --scan X:\LogCollect --out X:\巡检结果 --days 7
python app.py --scan X:\LogCollect --out X:\巡检结果 --days 7
```

`--scan` 支持目录或单个采集包；`--out` 为导出目录；`--days` 为近期窗口天数。退出码：0 表示全部解析完成，1 表示存在失败采集包。

## 构建

推荐通过以下命令生成发布包：

```powershell
python -m pip install -r requirements-dev.txt
python build_portable.py
```

构建使用独立缓存，执行单元测试和源码界面测试后打包，再解压最终 ZIP、实际启动 EXE 界面验证设备切换、告警及缩放；全部通过才生成 `dist/SHA256SUMS.txt`。`BUILD_INFO.json` 记录版本及源码摘要。

可单独运行成品界面自检：

```powershell
.\ServerLogInspector.exe --self-test-ui ui-result.json
```

便携版（推荐，启动不需要解压临时文件）：

```powershell
python -m PyInstaller --noconfirm --clean --onedir --windowed --name ServerLogInspector app.py
```

单文件版：

```powershell
python -m PyInstaller --noconfirm --clean --onefile --windowed --name ServerLogInspector app.py
```

单文件模式启动时会把运行库解压到临时目录。部分终端安全策略会拦截该行为（表现为 `Failed to extract VCRUNTIME140.dll: Permission denied`），此类环境请使用便携版。

## 兼容性

- 适配 PowerLeader PR210K/PR210KI 的 LogCollect 目录结构，不绑定具体 IP、序列号或采集日期。
- 不宣称通用支持所有厂商；其他 OEM 的采集包可能需要新增适配器。
- 目标平台 Windows 10/11 x64；源码在 Python 3.11 / 3.12 下验证。

## 已知限制

- 未读取操作系统日志，内存 CE 的故障颗粒定位仍需结合 OS 侧 EDAC/mcelog。
- 不解析所有 OEM 二进制 SEL，不支持任意 OS 日志或独立 smartctl JSON。
- 不连接 BMC 实时读取，结论仅代表采集包时点状态。
- 76 个采集包全量解析约 4–5 分钟，取决于磁盘和 CPU；解析在后台执行，可停止。
- 无法读取的项目不作为异常；「未见当前异常」仅指已解析的 BMC 记录，不能据此认定未采集的部件健康。

## 验证

- **v1.4.17**：复测四条内存换件记录，验证旧 ECC 仅进历史，明确硬盘故障及换件后的新告警仍保留。
- **v1.4.16**：检查各组第三列的独立表头（含 Z 列之后）、无合并单元格，以及原有补录公式和序列号原值。
- **v1.4.15**：检查横排各组独立引用、Z 列后的公式、前缀前导零，以及空前缀时保持日志原值；Windows 打包检查最终 EXE 的导出结果。
- **v1.4.14**：同批 13 台采集包回归，修正 3 台整机身份；逐槽核对 240 个有效 DIMM 序列号。Windows 打包脚本用合成采集包检查最终 EXE 的 XLSX 导出。
- 单元测试覆盖身份识别、时间换算、告警分类、RAID0、路径穿越、导出转义、重复采集去重。
- v1.1.0 曾在 76 台真实 LogCollect 采集包上回归：76/76 台 BMC 地址取自 BMC 网口配置，序列号取自 FRU，与采集目录记录一致，解析失败 0。
- 采集包改名并移出 IP 目录后，仍能正确识别 BMC 地址、序列号和型号。
- v1.3.1 在5台真实采集包上验证逐台切换、默认选择告警主机、告警与详情一致性、窗口缩放和空结果清理。
- `python smoke_ui.py` 使用合成设备验证上述交互，不依赖真实日志。
- 真实测试数据不随仓库分发。

验证细节见 [docs/VERIFICATION.md](docs/VERIFICATION.md)。

## 目录结构

```text
.
├── app.py                  # Tk 界面与命令行入口
├── view.py                 # 界面布局和样式
├── core.py                 # 采集包解析、检查、导出
├── fru_identity.py        # 整机 FRU 字段边界
├── report_xlsx.py         # XLSX 文本单元格导出
├── test_core.py            # 单元测试
├── smoke_ui.py             # 界面冒烟脚本
├── alarm_rules.json        # 告警规则
├── docs/
│   ├── CODE_SIGNING.md     # SmartScreen 与代码签名说明
│   ├── RELEASE_NOTES_v1.1.0.md
│   └── VERIFICATION.md     # 验证记录
├── CHANGELOG.md
├── LICENSE
└── README.md
```

## 安全与隐私

- 工具仅在本机读取文件，不联网、不上传、不修改服务器。
- 日志中的命令不会被解析执行；压缩包不会被整体解压到磁盘。
- 导出的 XLSX/CSV/JSON 包含 BMC 地址、服务器序列号和硬盘序列号，请按内部数据要求保管，不要连同真实采集包提交到公开仓库。

## 常见问题

### 首次运行提示“Windows 已保护你的电脑”

这是 Windows SmartScreen 对未签名、暂无下载信誉的程序的提示，不是病毒告警。处理方式：

- 解压前：右键下载的 zip → 属性 → 勾选“解除锁定” → 确定，再解压；
- 已解压：`Get-ChildItem .\ServerLogInspector -Recurse | Unblock-File`；
- 单次运行：点击“更多信息”→“仍要运行”。

对外分发建议使用 Authenticode 代码签名，具体方案和命令见 [docs/CODE_SIGNING.md](docs/CODE_SIGNING.md)。

## 版本记录

- **v1.4.17**：换件前的内存告警与当前异常分开，未采集的信息不作为告警。
- **v1.4.16**：内存补录表的整机序列号只放各组第三列顶部（C1、F1、I1……），不再合并；补录公式与对应表保留。
- **v1.4.15**：新增横排补录与服务器内存对应表；每台服务器一组三列，补录结果自动同步。
- **v1.4.14 及更早版本**：完整历史见 [CHANGELOG.md](CHANGELOG.md)。

## 贡献

欢迎提交 Issue 和 PR，要求见 [CONTRIBUTING.md](CONTRIBUTING.md)。请勿在 Issue 或 PR 中上传真实客户日志、BMC 地址和序列号。

## 许可

[MIT](LICENSE)

本项目为第三方运维工具，与 PowerLeader、华为及其关联公司无隶属关系，不代表厂商官方立场。

CPU与内存：右侧新增CPU、内存标签，逐项查看配置和日志来源。左侧显示服务器序列号；相同BMC地址、不同序列号的设备分别展示，可按序列号搜索。空DIMM槽位单独列出，缺失字段不推断为健康。

导出新增“内存明细.csv”：每条在位内存一行，包含服务器地址与序列号、槽位、型号、容量、速率、内存序列号、固件及健康状态，附日志来源。空槽位不作为在位内存导出，缺失或未知格式会明确标注。


x86 / AMI LCOC 支持（v1.4.7）
支持本次验证的 HUAQIN P6220 LCOC TAR采集包，包括.gz及无扩展名文件；其他x86厂商格式尚未验证。
通过FRU真实序列号区分同BMC地址设备；重复采集合并，展示最新采集时点。
内存可纠正ECC显示黄色；明确不可纠正ECC或电源硬件失败显示红色。电源输入异常显示黄色，不直接认定电源模块损坏。
SEL恢复事件保留在历史；实时传感器状态优先。正常在位位、关机和未提供传感器不当作硬件损坏。
CPU、内存清单来自BIOS缓存，不以缓存Health=OK覆盖当前告警。MEM_STATUS编号与物理DIMM槽位未核验，不强行关联。
未取得 RAID 物理盘、阵列状态时不输出相关告警；USB设备不当作业务硬盘。
采集时间取文件名，时区尚未核验；2000年等时钟异常事件保留原始时间，不认定为近期故障。
仅读取硬件日志白名单，不加载包内密钥、账户等配置。公开仓库与软件包不包含客户日志。


v1.4.7：补充XFUSION x86 LogCollect格式兼容。支持Fan1 Front/Rear双转子转速；内存及直通盘仅有槽位、缺少有效资产信息时标记数据不完整，不计入确认在位数量，不将默认OK/Normal作为健康结论。明确故障字段仍保留。仅有占位记录的硬盘不进入明细；原始日志仍可追溯。


v1.4.8 多厂商日志支持
新增HDM .7z封装的SDS、独立.sds解析：读取BaseBoard FRU、CPU/内存清单、传感器、LSI物理盘槽位及按盘序列号关联逻辑卷。已识别的 .sbe SEL 文本仅列于历史记录，不作为当前告警；其余内部事件不解码。7z展开上限256MB，SDS内部展开上限512MB，硬件成员上限16MB，不加载密钥与账户配置。
Lenovo .tzz、HPE .ahs现会出现在目录导入结果中，并在读取失败详情明确标注尚不支持解码；不静默忽略、不判断健康。其他HDM固件结构可能不兼容。
现有XFUSION/Huawei/KunLun的dump_info TAR格式继续使用原解析；只做格式验证，不生成客户批次分析报告。
源码运行需安装requirements-dev.txt；便携包已包含7z依赖，无需额外安装。

H3C HDM SDS：已解析的硬件快照可用于核对 NVMe 和内存资产。历史页及报告只列本格式可识别的 .sbe SEL 原文和偏移；不推断记录时间、告警级别或其他内部记录。当前结论仅依据已识别的硬件快照。

### v1.4.20 更新

内存明细与补录表显示经同包换件事件核验的完整序列号，保留原始短码和依据。未核验的短码不自动拼接。

### v1.4.21 更新

恢复左侧单行四项筛选与完整标签，保留快照范围说明和完整内存序列号导出。
