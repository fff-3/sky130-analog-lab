# SKY130 模拟电路复现与参数对照

复现 2.4 GHz 共源共栅低噪声放大器和 Tiny Tapeout 两级运放。基准组沿用上游电路尺寸，改值组分别调整射频匹配网络、米勒补偿支路。两组都用 ngspice 41 在相同条件下重新计算，另用本机 HSPICE P-2019.06-SP1-1 复核低噪声放大器的两个 TT 增益点。

[低噪声放大器网表](lna_core.cir) · [运放网表](ota_core.spice) · [仿真与改值脚本](simulate.py) · [HSPICE 复核数据](crosscheck.csv)

![Origin 绘制的 TT 仿真曲线，蓝色虚线为基准，绿色实线为改值，橙色点线为输入](comparison.png)

[Origin 矢量图](comparison.svg) · [绘图脚本](plot.py)

## 01　低噪声放大器的输入匹配

保持两组各 120 只 NMOS、偏置、漏极电感和 500 Ω 阻尼电阻不变。将源极退化电感 Ls 从 0.6 nH 降至 0.3 nH，同时把 Lg 从 21.094333 nH 调到 21 nH、输出匹配电容从 0.789836 pF 调到 0.79 pF、输出匹配电感从 9.281094 nH 调到 9.28 nH。按 2.4 GHz 下 Q = 10 重新计算串联损耗。下表反映组合调整的效果。

| TT · 1.8 V · 30 °C · 2.4 GHz | 基准 | 改值 |
|---|---:|---:|
| 正向增益 S21 | 14.145 dB | 15.488 dB |
| 输入反射 S11 | −13.549 dB | −21.305 dB |
| 输出反射 S22 | −12.896 dB | −12.894 dB |
| 反向传输 S12 | −43.957 dB | −42.870 dB |
| 噪声系数 | 2.809 dB | 2.768 dB |
| VDD 直流功耗 | 2.558 mW | 2.584 mW |
| 扫频最小 Rollett K | 10.71 | 8.33 |

**取舍**　输入匹配和增益改善，功耗增加约 1%，反向隔离与稳定裕量下降。TT、SS、FF 下两组各自的 401 个采样点均满足 K > 1 且 |Δ| < 1。SS 角增益从 8.16 提高到 8.80 dB，仍未达到上游 10 dB 目标。详见[三角结果](rf_summary.csv)和[典型角曲线数据](lna.csv)。

**计算方法**　50 Ω 端口分别激励，在 100 MHz 至 10 GHz 对数扫频。用复数 S 参数线性插值到 2.4 GHz，噪声系数用 dB 插值。关闭外部负载热噪声，从输入等效噪声功率谱扣除仿真温度下源电阻热噪声，按 290 K 归一化。HSPICE 在 2.4 GHz 直接求值，1 V 开路激励下 S21 的 dB 值为 VDB(out) 加 6.0206 dB。两组与 ngspice 的差异均小于 0.004 dB。

## 02　两级运放的闭环补偿

从当前原理图对应的 post_sim/opamp.spice 取出 13 只 MOS 管及补偿支路，保留虚设器件。该文件是原理图级网表。采用 VDD = EN = 1.8 V、外部 5 µA 参考电流、25 pF 负载，输出接反相端。同相端输入 0.9 V 直流偏置叠加 5 kHz、0.4 V 峰峰值正弦。对比固定温度 27 °C 下的确定性响应。

| TT · 单位增益跟随器 | 基准 | 改值 |
|---|---:|---:|
| MIM 电容边长 W × L | 30 × 30 µm | 25 × 25 µm |
| 串联高阻多晶硅电阻长度 / 宽度 | 5 / 0.35 µm | 6 / 0.35 µm |
| 闭环半功率带宽 | 4.473 MHz | 6.432 MHz |
| 末周期跟随误差 RMS | 0.211 mV | 0.148 mV |
| 输出峰峰值 | 400.019 mV | 400.019 mV |
| VDD 静态电流（不含外部参考源） | 66.68 µA | 66.68 µA |

减小补偿电容面积后重新调整串联电阻。对比时兼顾闭环带宽和峰化。改值后 TT、SS、FF 的仿真闭环带宽分别为 6.43、6.09、6.75 MHz，三角最大峰化约 0.041 dB。这里的带宽取相对 10 Hz 幅值下降 3.0103 dB 的首个交点。闭环带宽与开环单位增益频率、相位裕度是不同指标。

[三角结果](ota_summary.csv) · [闭环交流响应](ac.csv) · [末周期波形](ota.csv)。瞬态仿真 600 µs，末周期按 100 ns 间隔插值，用输入输出之差计算 RMS，包含相位滞后和直流偏差。展示用 CSV 每 5 点抽取一点。

## 03　复现步骤

1. 安装 Python 3.10 或以上版本和 ngspice。无需第三方 Python 库。只想重画仓库中的曲线，可直接跳到「用 Origin 重画曲线」。
2. 下载 [SkyWater 基础器件模型固定版本](https://github.com/google/skywater-pdk-libs-sky130_fd_pr/archive/f62031a1be9aefe902d6d54cddd6f59b57627436.zip)，在仓库外解压，将包含 cells 和 models 的目录命名为 pdk。例如仓库及 inputs 目录并排放置，模型目录为 ../inputs/pdk。建议使用较短的英文路径。
3. 在仓库根目录运行以下命令。输出目录必须是新目录。Windows 可将 python 换为 py，使用 --ng 指定 ngspice_con.exe 的绝对路径。

~~~sh
python simulate.py ../inputs ../run_01 --corners
~~~

4. 若已配置 HSPICE，在仿真命令末尾追加 `--hs /absolute/path/to/hspice`。脚本在输出目录生成本地模型适配文件，把 NMOS 子电路参数移至端口声明行并转换表达式引号。修改仅作用于本地派生文件。HSPICE 仅复核 TT 下低噪声放大器的 S21。
5. 查看 tt_baseline 和 tt_modified 里的 lna/test.cir、ota/test.cir 及 run.log。继续实验时，在 simulate.py 中调整 RF_NEW（Lg、Ls、Cmatch、Lmatch，单位 nH、nH、pF、nH）或 OTA_NEW（MIM 正方形边长、电阻长度，单位 µm），保留基准组，新建输出目录重新运行。

## 用 Origin 重画曲线

1. 将 [plot.py](plot.py)、[lna.csv](lna.csv)、[ac.csv](ac.csv) 和 [ota.csv](ota.csv) 放在同一目录，例如 `D:\sky130`。要对比自己修改的参数，将 `plot.py` 复制到新仿真的输出目录，使用该目录中的三份 CSV。
2. 在 OriginPro 2027 中新建空白工程，打开「窗口」菜单中的「脚本窗口」。把下面一行中的路径改成脚本实际路径，选中整行并按回车。脚本使用 Origin 内置 Python 和 originpro 模块，保存时会包含当前工程中的所有页面。

~~~text
run -pyf "D:\sky130\plot.py";
~~~

3. 在脚本同级的 `OriginFigures` 中打开 `SKY130.opju`。工作簿 `SKY130 simulations` 包含 Radio、Gain 和 Wave 三张表。可编辑六张单图和一张三行两列的合并图。脚本同时导出 PNG、SVG 和 PDF。再次运行前请先备份同名输出文件。
4. 如果只需要整理数据，可用系统 Python 执行 `python plot.py --data-only`。此模式仅生成三张绘图数据表，无需安装 Origin。

## 04　范围与来源

- [Harischandran / sky130-2p4ghz-cmos-lna](https://github.com/Harischandran/sky130-2p4ghz-cmos-lna/blob/4be81782f3b097639424e10c78f0ae74abfd955e/simulations/lna_cascode_finite_q.cir) 的有限 Q 网表为射频基准，保留 [MIT 许可](LICENSE-LNA.txt)。为适配 ngspice，独立构建双端口和噪声测试。上游几何设置触发器件源漏电导重置为 1000 S 的警告，基准和改值组均保留该行为。噪声仅作模型内对照，HSPICE 未复核噪声。
- [rajinthanr / ttsky_opamp](https://github.com/rajinthanr/ttsky_opamp/blob/ed131e245a3a90c55f17c12b8432fd84c90d7f71/post_sim/opamp.spice) 使用 [Apache-2.0 许可](LICENSE-OTA.txt)。补偿参数以该网表和 xschem/opamp.sch 为准，区别于 temporary 目录中的旧版。参照上游跟随器测试重新搭建确定性测试台，以电流源提供参考偏置。ngspice 使用 wnflag=1 处理多指 MOS 分档，保留 MIM 标称项，去除不兼容的 dev/gauss 随机项，电阻失配斜率取零。
- 也可将上述固定版本的完整仓库分别命名为 lna 和 ota，放到 pdk 同级，程序会校验上游网表摘要并读取原件。脚本和报告由 AI 辅助完成，改动包括匹配及补偿参数、仿真器适配、自动提取指标与绘图。
- 全部为晶体管级仿真。只改变 MOS 工艺角，阻容取标称值。未覆盖完整 PVT、随机失配、版图寄生、电磁仿真和硅片实测。仓库不含工艺库、商业软件或授权文件。

