# FastWake 1.0.0 · Ultra 预览版

基于上游 6009a5f，针对变色龙休眠后贴近手机或读头的首次感应。仅支持 Ultra，S140 7.2.0，DFU 应用版本 1。请先备份槽位和设置。

- **Ultra-6009a5f-FastWake.1-DFU.zip** 为快速唤醒版，构建号为 `v2.3.0-17-g6009a5f-FastWake.1`。
- **Ultra-6009a5f-StockRebuild-DFU.zip** 为按同一上游版本本地重编的恢复包，仅恢复应用程序。
- **FastWake-against-6009a5f.patch** 包含五个唤醒及休眠逻辑文件的修改。
- **SHA256SUMS.txt** 用于核对上述三个文件。

默认完整灯效下，主机测试中消除了感应前 380–500 ms 固定等待。128 组场景和保护延时、再次贴近、低电量等测试通过。一台 Ultra 已完成刷写、重启和版本回读。实际贴近到识别耗时仍待测量。

[安装、恢复及构建说明](https://github.com/oldcatnine/ChameleonUltra-FastWake/tree/v1.0.0#readme)
