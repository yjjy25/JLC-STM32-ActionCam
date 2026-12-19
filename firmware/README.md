# TRAIL 407 固件与主机回放

## 在电脑上验证录像文件

需要 Python 3.10 以上、可在终端运行的 GCC 和 OpenCV。以下命令从仓库根目录执行。推荐创建单独的 Python 虚拟环境，避免与已有图像工具的依赖发生冲突。

```sh
python -m pip install numpy opencv-python-headless
python firmware/tests/media.py
```

程序生成带 **SYNTHETIC** 字样和递增帧号的 320 × 240 合成图卡，用与单片机相同的 [C 写入器](src/recorder.c) 录入 `firmware/build/host/SYNTH.AVI`。逐帧比对 JPEG 字节、填充、块长度、索引和实际解码像素。预计看到 `PASS decoded=75/75, index=75/75`。测试使用虚拟的 7508 ms 时长，不能用来判断实机速度。使用不同 JPEG 编码器时字节数会变化。本次使用 OpenCV 5.0.0 和 NumPy 2.5.1，FFmpeg 也完成无错误解码。

故障测试覆盖截断前缀、非法段长、帧尺寸不符、写满 600 帧、重复收尾，以及逐次注入写、定位和同步故障。发生 I/O 故障后当前段锁定，禁止继续追加。JPEG 检查只支持 OV2640 预期的 8 位基线单扫描，预检结构与边界，完整内容另由解码器确认。

## 容器与限制

单段最多 600 帧，每帧上限 96 KiB。每个 JPEG 作为关键帧写成 AVI 1.0 的 `00dc` 块。正常收尾时写入 `idx1`，并用有效帧数和记录时长生成平均播放速率。播放器按该平均速率匀速回放，不能保存每一帧实际的采集间隔。无音轨。写入器可周期性回填未带索引的头部并同步文件，但突发断电或拔卡仍可能损坏 FAT 与最后一段录像。

## 交叉编译与自检

安装 [Arm GNU Toolchain](https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads) 的 arm-none-eabi 工具链及 [STM32CubeF4](https://github.com/STMicroelectronics/STM32CubeF4) 1.28.3（含 CMSIS 子模块）。把工具链 bin 目录加入当前终端 PATH，或用 `--bin` 指定。Cube 默认位于用户目录下的 `STM32Cube/Repository/STM32Cube_FW_F4_V1.28.3`。可用 `--cube` 指向其他位置。

```sh
python firmware/build.py
```

构建使用 Cortex-M4F 硬浮点配置。脚本验证栈顶与复位入口，链接器强制采集缓冲放进 DMA 可访问的 SRAM 并预留至少 12 KiB 栈。生成目录是 `firmware/build/`，含 ELF、HEX、BIN 与映射文件。构建脚本不连接调试器，不烧录。

`sensor-probe` 是首板自检程序。上电前检查供电、接口方向、绝缘和限流。先以受控电源验证 3V3，断电后装摄像头。J3 的 6 脚接 3.3 V TTL 接收端，3 脚共地，115200 8N1。USB-C 没有串口数据。探测程序只报告 SYS 电压、PG 状态、传感器编号和 QVGA/VGA JPEG 长度，绝不写卡。预期读到十进制 38/65 或 38/66。这里只验证过交叉编译，仍需上板查看真实输出。

- HSI 16 MHz 作为 PA8 的 XCLK，内核 96 MHz。软 SCCB 使用 PB10/PB11，模组须带上拉。PD11 只拉低或释放 RESET。DCMI 在 DMA2 Stream1 Channel1 上单次采集，预设 VSYNC 高有效、HREF 在高电平传送数据、PCLK 上升沿取样。采集逾时 750 ms。若 ID 正确但多次无帧，先用示波器核对信号，再按测量值尝试 `--vsync-high 0` 或 `--pclk-rising 0`，一次只改一个条件。
- PC0 的 1:2 分压取自开关后的系统电源。电压估算依赖 VDDA 和阻值误差，可用 `--vdda-mv 3290` 等实测值校准。PC1 仅判断外部电源是否有效，不能推导充满状态。
- 参考[微雪 OV2640](https://www.waveshare.com/wiki/OV2640_Camera_Board) 和 [OV2640 寄存器表](https://github.com/espressif/esp32-camera/tree/823cf9d4056e47a926a095d9f7a3a250a9ee99cd/sensors/private_include)。仅移植 Espressif 的传感器初始化表，删去无关模式并改为 STM32 闪存常量，寄存器定义源于 OpenMV。保留原始版权和 [Apache 2.0、MIT 许可](third_party/ov2640/)。CMSIS 启动文件和系统时钟文件由本机 STM32CubeF4 提供。

## 存储卡与数据保护

`card-probe` 为只读探测目标，串口报告 PD8 电平、是否识卡及空间门槛。用已备份的 4–32 GB SDHC 和 FAT32 分区，先验证空槽和插卡电平。默认插卡 PD8 为低，若实测相反则使用 `--inserted-level 1` 重编。驱动支持 SD v2 初始化，SPI2 在 375 kHz 识卡，数据阶段 12 MHz，封装和实际吞吐量均需上板测。无 exFAT、格式化或删旧片循环功能。首次统计空闲簇会扫描 FAT，大卡可能较慢。

```sh
python firmware/tests/card.py
```

本测试只在程序内存和构建目录下生成 8 MiB 的 FAT16 镜像，不访问物理盘。预期出现 `decoded 37/37 frames`。先运行媒体测试，再检查断卡后零写入、卡满预留、短写/错误处理、新建文件同名避让、无帧取消、重挂载。Python 另行逐簇读取双 FAT、旧文件和新照片，从镜像提取 AVI 进行解码。这里覆盖共享的 FatFs 与录制代码，未模拟 SPI 的电气时序。FAT32 仍须用实际卡验证。

文件名格式 `TC000000.JPG`、`TC000001.AVI`，只允许新建。每 10 帧更新头并同步一次，剩余空间不足 160 KiB 就停止接收新帧，尽量为封尾保留空间。未装独立实时时钟，目录日期使用 2026-01-01 占位。若掉电、掉卡，先复制卡内数据，再检查或修复副本。

文件系统为 STM32CubeF4 1.28.3 内的 [FatFs R0.12c](https://elm-chan.org/fsw/ff/)（ChaN，2017），保留 [ff.c 中的许可](third_party/fatfs/ff.c)。本项目自配 ffconf.h、固定宽度整数类型和 SPI2 块设备驱动。

## 取景窗口和背光

`view-probe` 用于验证微雪 [0.96 英寸 160 × 80 ST7735S](https://www.waveshare.com/wiki/0.96inch_LCD_Module) 取景，不写卡。SPI1 仅发送，预设 12 MHz。横屏使用 MADCTL 0xA8，起点偏移 (1, 26)，BL 接 TIM3 通道 3，经模组自带三极管调光。面板参数取自[微雪示例](https://files.waveshare.com/upload/8/8d/LCD_Module_code.zip)，参见[许可](third_party/Waveshare-LCD.txt)。JPEG 解码用 [ChaN TJpgDec R0.03](third_party/tjpgd/tjpgd.c)，启用缩小和 RGB565。取景缓冲与解码区占 CCM 31 KiB。SPI 无面板回读，软件不能检测屏幕是否实际点亮。

```sh
python firmware/tests/view.py
```

预期 QVGA 和 VGA 两行 PASS。合成图卡经过单片机同款 C 解码器，保留四个边角，缩放成 104 × 78。测试要求 8112 个目标像素各写一次，之后和 OpenCV 解码结果对比。右侧为状态栏。下图由软件帧缓冲放大，屏幕安装、色序与亮度有待实测。

![合成图卡取景测试](../outputs/firmware/synthetic-view.png)

## 相机应用与验收

完整应用为 [trail407.hex](../outputs/firmware/trail407.hex)。[构建目录快照](../outputs/firmware/) 另含三个独立自检目标和去调试信息的 ELF。使用 Arm GCC 15.2.1 和 STM32CubeF4 1.28.3 默认配置生成。跨平台构建时使用相对路径，执行 `python firmware/build.py --package` 可更新这些文件。脚本逐行验证 HEX 校验字节和地址范围，再与 BIN、去调试后的 ELF 导出的可烧写内容比对。

| 目标 | Flash 字节 | 普通 SRAM 字节 | CCM 字节 | 用途 |
|---|---:|---:|---:|---|
| sensor-probe | 4176 | 98320 | 0 | 串口报告相机帧边界和尺寸 |
| card-probe | 4648 | 3020 | 0 | 卡检电平和文件系统检查 |
| view-probe | 11292 | 98320 | 31744 | 两种分辨率轮换取景 |
| trail407 | 22148 | 101928 | 31744 | 带存储和控制的相机 |

以上为链接器静态占用，不含运行栈峰值。CMSIS 和 CMSIS Device 来自 Arm 与 ST（含 ST 2017 启动和系统文件，STM32CubeF4 包列为 [Apache 2.0](third_party/ov2640/LICENSE-Apache-2.0.txt)）。二进制包含工具链的 newlib 和 GCC 运行时支持。未连接调试器、未烧录、没有实拍结果。

### 操作

1. 通过限流电源和模组自检后再试主应用。开机不录制，插卡稳定 250 ms 后检查 FAT 和传感器。首次统计卡空间时等待检查结束。
2. 默认 VIDEO。SW3 短按起录，再按一次正常收尾。黄灯指示录制或写照片，看到 SAVED 后再操作电源。录像中 MODE 不切换模式。系统总开关是硬断电，无法保证自动收尾。
3. 待机时短按 SW4 在 VIDEO 和 PHOTO 间切换。PHOTO 下按 SW3 采集一张 640 × 480 JPEG，成功或失败均有反馈。录像使用 320 × 240 MJPEG，超过 600 帧就另开新段，段间有空隙。拍摄、写卡和缩小显示串行执行，不能保证连续帧率。照片超过缓冲上限会失败。
4. 取景空闲 15 秒调暗，60 秒停摄像头时钟并熄屏。待机时长按 SW4 至少一秒再松开也能熄屏。按 SW4 唤醒。这里仍有 MCU 与稳压器待机电流。
5. SYS ≤3.30 V 时尝试封尾并锁定，检查供电后，需 ≥3.50 V 并按 SW4 才重试。这是软件阈值，不能取代电池保护或测量电芯电压。连续三帧采集失败也停止。拔卡会丢弃文件句柄，若已断开则不再写入，最后一段可能不完整。排除原因后按 SW4 或拔插卡重新检查，不会自动重新录制。关闭充电的 R7 不受软件控制。

```sh
python firmware/tests/controller.py
```

预期包括 `603 frames split 600+3`、`PASS low SYS` 和 `PASS nearly full card`。主机上使用真实应用状态机、FatFs 和 AVI 代码，替换时钟、按键输入、相机与扇区设备。覆盖上电长按抑制、按键抖动、重试、SD 故障、低压、计时器回卷和休眠。此结果无法证明实体卡的可靠性、光学效果或电池安全。
