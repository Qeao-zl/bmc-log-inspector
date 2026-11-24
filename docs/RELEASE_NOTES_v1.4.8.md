新增HDM SDS/7z硬件快照解析，支持CPU、内存、传感器、LSI硬盘槽位和阵列关联。

SDS二进制事件暂未解码，明确显示数据缺项。Lenovo TZZ、HPE AHS暂不支持解码，导入时给出明确原因，不再静默跳过。现有dump_info TAR格式回归保留。

完整解压ZIP后运行EXE，无需Python或7-Zip；附README及依赖许可，当前未签名。本次只验证格式兼容，未生成服务器批次分析报告。
