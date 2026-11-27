服务器日志巡检工具 v1.4.15

一、直接运行
适用于Windows 10/11 64位。将ZIP完整解压到本地文件夹，双击ServerLogInspector.exe。
无需安装Python。必须保留_internal目录、alarm_rules.json和其他随包文件；不要单独拷贝EXE。

二、使用方法
1. 点击“导入目录”或“导入采集包”。
2. 左侧底部显示处理进度、完成数量、百分比和耗时。大包处理需要时间。
3. 左侧选择服务器，查看告警、设备资料、硬盘和日志原文。故障红色、警告黄色、数据缺项灰色。
4. 点击“导出报告”，选择可写入的目录。导出包括 XLSX、HTML、CSV 和 JSON。Excel/WPS 请打开硬件巡检明细.xlsx，编号保持原值。
   “内存序列号补录”一台服务器占三列（A:C、D:F、G:I……）；填各组第一列，第三列自动拼接。

三、当前已知情况
用户反馈导出到C盘桌面时出现“WinError 5 拒绝访问”，改选其他盘后可正常导出。
这是目标目录写入被系统拒绝，并不代表整个C盘不能使用。具体是目录权限还是安全软件拦截，尚未确认。
出现此提示后，重新点击“导出报告”，选择有写入权限的目录，例如D:\巡检报告。
失败时可能保留不完整的输出文件，不要当作完整报告使用。
无需关闭系统安全防护，软件不要求管理员权限。

四、签名与隐私
当前发布包未签名，Windows可能显示SmartScreen提示；免费签名申请尚未确认提交成功。
软件仅在本机读取日志，不联网、不上传、不连接或修改服务器。
巡检结论反映采集包时点，导出含设备地址和序列号，请妥善保存。

项目与更新：https://github.com/Qeao-zl/bmc-log-inspector
本版本发布页：https://github.com/Qeao-zl/bmc-log-inspector/releases/tag/v1.4.15
Windows ZIP：https://github.com/Qeao-zl/bmc-log-inspector/releases/download/v1.4.15/ServerLogInspector_v1.4.15.zip
SHA256 校验：https://github.com/Qeao-zl/bmc-log-inspector/releases/download/v1.4.15/SHA256SUMS.txt
在下载目录打开 PowerShell，运行 Get-FileHash -LiteralPath './ServerLogInspector_v1.4.15.zip' -Algorithm SHA256，与校验文件核对。
详细说明见同目录README.md。

CPU与内存：右侧新增CPU、内存标签，逐项查看配置和日志来源。左侧显示服务器序列号；相同BMC地址、不同序列号的设备分别展示，可按序列号搜索。空DIMM槽位单独列出，缺失字段不推断为健康。

导出新增“内存明细.csv”：每条在位内存一行，包含服务器地址与序列号、槽位、型号、容量、速率、内存序列号、固件及健康状态，附日志来源。空槽位不作为在位内存导出，缺失或未知格式会明确标注。


x86 / AMI LCOC 支持（v1.4.7）
支持本次验证的 HUAQIN P6220 LCOC TAR采集包，包括.gz及无扩展名文件；其他x86厂商格式尚未验证。
通过FRU真实序列号区分同BMC地址设备；重复采集合并，展示最新采集时点。
内存可纠正ECC显示黄色；明确不可纠正ECC或电源硬件失败显示红色。电源输入异常显示黄色，不直接认定电源模块损坏。
SEL恢复事件保留在历史；实时传感器状态优先。正常在位位、关机和未提供传感器不当作硬件损坏。
CPU、内存清单来自BIOS缓存，不以缓存Health=OK覆盖当前告警。MEM_STATUS编号与物理DIMM槽位未核验，不强行关联。
未取得RAID物理盘、阵列状态时明确显示数据缺项；USB设备不当作业务硬盘。
采集时间取文件名，时区尚未核验；2000年等时钟异常事件保留原始时间，不认定为近期故障。
仅读取硬件日志白名单，不加载包内密钥、账户等配置。公开仓库与软件包不包含客户日志。


v1.4.7：补充XFUSION x86 LogCollect格式兼容。支持Fan1 Front/Rear双转子转速；内存及直通盘仅有槽位、缺少有效资产信息时标记数据不完整，不计入确认在位数量，不将默认OK/Normal作为健康结论。明确故障字段仍保留。未知槽位保留在导出清单中并注明，便于追溯。


v1.4.8 多厂商日志支持
新增HDM .7z封装的SDS、独立.sds解析：读取BaseBoard FRU、CPU/内存清单、传感器、LSI物理盘槽位及按盘序列号关联逻辑卷。同包二进制事件尚未解码，会显示数据缺项；不会宣布整机无异常。7z展开上限256MB，SDS内部展开上限512MB，硬件成员上限16MB，不加载密钥与账户配置。
Lenovo .tzz、HPE .ahs现会出现在目录导入结果中，并在读取失败详情明确标注尚不支持解码；不静默忽略、不判断健康。其他HDM固件结构可能不兼容。
现有XFUSION/Huawei/KunLun的dump_info TAR格式继续使用原解析；只做格式验证，不生成客户批次分析报告。
源码运行需安装requirements-dev.txt；便携包已包含7z依赖，无需额外安装。
