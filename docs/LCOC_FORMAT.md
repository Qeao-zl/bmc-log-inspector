# AMI LCOC 解析边界

IPMI位定义依据：
- https://github.com/ipmitool/ipmitool/blob/master/lib/ipmi_sensor.c
- https://github.com/ipmitool/ipmitool/blob/master/include/ipmitool/ipmi_sel.h

sensor list的离散状态按s_data2、s_data3顺序显示，不能当作常规小端整数。s_data3最高位保留。仅对已识别名称类别解码，不把所有非零状态视为异常。

SEL别名仅通过同包SEL_List与SEL_RawData记录ID关联，不猜测槽位偏移。清除记录不会升级为当前故障；传感器快照优先。无法关联当前传感器且近期未恢复的记录仅提示警告。

BIOS inventory为缓存；DIMM DeviceLocator与MEM_STATUS编号关联未经核验。保留原始编号和独立资产清单。电源输入异常不等价于电源模块损坏。温度/电压阈值越限提示警告。
