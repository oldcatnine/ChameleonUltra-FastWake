# ChameleonUltra FastWake

让休眠中的 Chameleon Ultra 在贴近手机或读头时更快开始感应。射频唤醒时直接显示当前槽位，跳过开机扫灯。正常按键开机保留原来的灯效。

[下载快速版和恢复包](https://github.com/oldcatnine/ChameleonUltra-FastWake/releases/tag/v1.0.0) · [版本说明](docs/release-v1.0.0.md) · [上游代码](https://github.com/RfidResearchGroup/ChameleonUltra/commit/6009a5fb8adbb92d3efb548eaac9e501bd179801)

## 能省多少时间

主机测试运行固件里的灯效循环、唤醒分支和模式切换逻辑，累计从判断唤醒来源到开启感应之前调用的固定延时。下表按读头唤醒、设备此前已关闭主动读卡电路的情况统计。

| 灯效 | 上游固定等待 | FastWake 固定等待 |
| --- | ---: | ---: |
| 完整（默认） | 380–500 ms，随槽位变化 | 0 ms |
| 对称 | 900 ms | 0 ms |
| 简洁或关闭 | 60 ms | 0 ms |

实际识别还要经过芯片启动、闪存加载、时钟稳定和手机轮询。已在一台 Ultra 上完成 USB DFU，重启后读回新版本，活动槽和八个槽的类型保持一致。尚未测量实机从贴近到完成识别的时间。

从主动读卡切回模拟模式、读卡电路仍开启或首次上电时，保留 60 ms 稳定等待。射频唤醒后再休眠时跳过关机灯效，在保存期间重新检测到场时可取消休眠。保留低电量提示和休眠前的 50 ms 引脚稳定等待。

## 安装与恢复

仅适用于 **Chameleon Ultra**，硬件号 0，SoftDevice S140 7.2.0（0x0100），DFU 应用版本 1。请先备份槽位和设置。与 Lite 或其他硬件不兼容。若引导程序拒绝版本或签名，请停止更新并核对设备。

1. 在 Releases 下载文件名含 `FastWake.1-DFU` 的 ZIP，用 `SHA256SUMS.txt` 核对文件。保留 ZIP 原样。
2. 通过 USB 连接并在 ChameleonUltra GUI 的 DFU 本地固件升级入口选择 ZIP。更新时保持供电。包中只有应用，不替换 Bootloader 或 SoftDevice。
3. 重启后查看构建号 `v2.3.0-17-g6009a5f-FastWake.1`。断开 USB，等灯灭后用同一台手机和同一槽位测试。需要恢复时，通过同一入口选择 `StockRebuild` 包。该包由上游源码本地重编，无法恢复用户数据。

## 从源码构建

使用 GNU Make、Git、Arm GNU 工具链和 POSIX shell。发布构建使用 GCC 12.2.1，工具链目录应以斜杠结束。以下命令在仓库根目录执行。

```sh
make -j4 -C firmware/application CURRENT_DEVICE_TYPE=ultra GNU_INSTALL_ROOT=/opt/arm-gnu-toolchain/bin/
```

应用输出在 `firmware/objects/application.hex` 和 `application.bin`。制作 DFU 包还需要设备信任的签名密钥，仓库不分发私钥。打包参数见[上游构建脚本](https://github.com/RfidResearchGroup/ChameleonUltra/blob/6009a5fb8adbb92d3efb548eaac9e501bd179801/firmware/build.sh)。本项目只发布应用包。恢复版取自本仓库 `upstream-6009a5f` 标签，编译时指定 `GIT_VERSION=v2.3.0-17-g6009a5f APP_FW_SEMVER=2.3.0`，请在独立干净目录中构建。

## 测试与验包

需要 Python 3.10+ 和主机 C 编译器。对照测试通过 Git 读取标签，下载源码压缩包的用户可跳过对照测试。验包脚本需要 Python 的 cryptography 包。

```sh
git fetch --tags
python tools/test_wake.py --baseline
python tools/test_wake.py
python -m pip install cryptography
python tools/verify_application.py Ultra-6009a5f-FastWake.1-DFU.zip --version 1
```

附加 `--hex firmware/objects/application.hex --bin firmware/objects/application.bin` 可逐字节比对本地镜像。不同工具链可能产生不同二进制文件。签名校验用于核对引导程序兼容性，下载来源和文件摘要也应独立核对。

## 来源与许可

独立社区修改版，基于 [RfidResearchGroup/ChameleonUltra](https://github.com/RfidResearchGroup/ChameleonUltra) 的应用、公共代码和 SDK。感谢[上游贡献者](AUTHORS.md)。本项目修改采用 [GPL-3.0](LICENSE)。Nordic SDK 和其他第三方组件沿用各自许可，详见 [SDK 许可文件](firmware/nrf52_sdk/documentation/licenses.txt)。
