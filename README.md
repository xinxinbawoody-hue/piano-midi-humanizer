# 流行钢琴 MIDI 力度拟人化工作台 (Pop Piano MIDI Humanizer)

一个专门面向**流行钢琴（Pop Piano）**的 MIDI 力度（Velocity）拟人化处理工具。  
你可以直接把机械、呆板的 `.mid` 文件拖进网页，软件会自动识别主旋律、伴奏内声部、低音根音与乐句起伏，重塑像真人演奏一样的呼吸感，并支持**网页内实时 A/B 对比试听**与**无损导出 MIDI**。

---

## 核心功能

1. **流行钢琴专项拟人化算法（离线可用，无需 API Key）**
   - **声部分离**：自动区分右手高音主旋律（突出歌唱感）、左手低音根音（稳重托底）与中间柱式/分解和弦（柔和退让）。
   - **4 套流行风格预设**：
     - `流行抒情 (Pop Ballad)`：慢歌呼吸感、细腻渐强收尾
     - `流行副歌 (Pop Chorus)`：强拍与反拍推进感、更有张力
     - `日系流行 / ACG`：高速分解和弦顺滑、上行晶莹明亮
     - `R&B / Neo-Soul`：2/4 反拍律动强调、内声部轻柔如羽毛
   - **自然乐句呼吸**：自动划分乐句并生成拱形渐强/渐弱曲线，快速连音防“机关枪”效应，叠加受控微波动与软限幅防爆音。
   - **句内强弱**：自动找出短小的音型。下行音型强调第一个音再减弱，上行音型逐渐加强。
   - **段落轻重**：每段都有明确的力度目标，可在网页里选「很轻 / 轻 / 中 / 重 / 很重」和走向，选择会按文件名记住。
   - **左右手平衡**：独奏时，伴奏始终低于最高旋律线，越轻的段落留出的差距越大。
   - **无损写回原轨**：只修改音符力度（`velocity`），完整保留原曲所有音轨、踩踏板（CC64）、曲速（BPM）、拍号与音符时值。

2. **可选 AI 乐句导演（支持接入大模型，不填也能用）**
   - 不填 API Key 时，默认使用内置**本地智能分段分析**，根据每小节音符密度和音域自动识别前奏、主歌、副歌与尾奏。
   - 如果你有 DeepSeek / OpenAI / 本地 Ollama 等兼容 OpenAI 格式的接口，在界面底部展开 `AI 乐句导演` 填入 Key 与演奏情绪要求，即可由 AI 先理解曲式结构再指挥力度编排。

3. **流行钢琴自动延音踏板（CC64）**
   - 根据和声变化、低音根音换拍、小节线及流行抢拍（Syncopation）自动生成切分延音踏板；遇到休止呼吸或低音区密集跑动会自动抬起防浑浊。
   - 支持 4 种模式：`智能补全`（无踏板时自动加）、`强制重编`、`仅保留原踏板`、`清除踏板`。

4. **本地 `.sf2` 真钢琴采样音源试听与 A/B 实时对比**
   - 直接挂载本地 SoundFont 2（`.sf2`）真钢琴音源（如 Steinway `D274 V4.sf2` 多力度分层采样），无需另外安装外部合成器软件，按需读取采样片段并结合 CC64 延音踏板物理特性渲染立体声试听。
   - 也可随时切回「内置轻量合成音色」，零等待即时试听。
   - 双层联动画布：**钢琴卷帘窗（Piano Roll）** + **延音踏板轨道** + **逐音符原版/拟人力度柱状图对比**，播放过程中支持随时 A/B 热切换「拟人化版」与「原版对比」。

---

## 快速开始

### 方式一：下载免安装版（推荐，不需要安装 Python）
**Windows 版：**
1. 在[下载页面](https://github.com/xinxinbawoody-hue/piano-midi-humanizer/releases/latest)的 Assets 里点 **`PianoMidiHumanizer.zip`** 下载。不需要安装 Python，只支持 64 位 Windows 10 / 11。
2. 右键压缩包 →「全部解压缩」。一定要先解压，不能在压缩包里直接打开。
3. 双击解压出来的 **`start.bat`**，等几秒，浏览器会自动打开软件页面。
4. 如果弹出「The publisher could not be verified / 无法验证发布者」，点「Run / 运行」。这是因为 `start.bat` 没有数字签名。如果杀毒软件提示发现病毒或威胁，请不要继续，并告诉作者。
5. 使用期间不要关闭黑色窗口，关掉它就会退出软件。

**Mac 版：**
1. 点左上角苹果菜单 →「关于本机」看芯片，在同一个下载页面的 Assets 里下载对应的文件，不需要安装 Python：
   - 写着 Apple M1、M2、M3 等（macOS 11 及以上）：**`PianoMidiHumanizer-Mac.zip`**
   - 写着 Intel（macOS 10.15 及以上）：**`PianoMidiHumanizer-Mac-Intel.zip`**
2. 双击解压，把 `PianoMidiHumanizer` 拖到「应用程序」文件夹，再双击打开。
3. 第一次会提示无法验证，点「完成」，然后打开「系统设置 → 隐私与安全性」，往下找到「仍要打开」并点击，再次弹出提示时点「打开」。这是因为软件没有经过苹果的付费认证。如果提示的是「包含恶意软件」，请不要继续，并告诉作者。
4. 浏览器会自动打开软件页面。使用期间不要关闭写着「软件正在运行」的小窗口，关掉它就会退出软件。

不加载音源也能用，默认是内置的简单音色。想听真钢琴音色，可以下载免费的 [Salamander Grand Piano](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html)（作者 Alexander Holm，CC BY 3.0），解压（Windows 可以用 [7-Zip](https://www.7-zip.org/)，Mac 双击即可）出 `.sf2` 文件，在「钢琴音源」里填入它的完整路径，再点「加载」。

### 方式二：用源码双击启动
需要先安装 Python 和依赖。直接双击项目目录里的 **`start.bat`**，会自动启动本地服务并在浏览器打开：
`http://127.0.0.1:8765`

### 方式三：终端启动 Web 工作台
```bash
python app.py
```

> 本项目已设计为极简依赖（仅需 `mido`、`numpy`、`requests`），如更换电脑运行，先执行一次 `pip install -r requirements.txt` 即可。

---

## 命令行批量处理（可选）

除了网页界面，还附带了 `cli.py` 方便处理单个文件或整个文件夹：

```bash
# 处理单个文件（使用流行抒情预设）
python cli.py my_piano.mid -p pop_ballad

# 批量处理整个文件夹
python cli.py ./midi_folder -o ./output_folder -p pop_chorus
```

---

## 项目目录结构

```text
piano-midi-humanizer/
├── app.py                  # 本地 Web 服务入口 (http://127.0.0.1:8765)
├── cli.py                  # 命令行批量处理工具
├── start.bat               # Windows 一键启动脚本
├── .github/workflows/      # 自动测试并打包 Windows 和 Mac 版
├── requirements.txt        # Python 依赖清单
├── packaging/              # 免安装版的打包脚本
├── humanizer/
│   ├── midi_io.py          # MIDI 解析、节拍/时间映射与无损写回
│   ├── presets.py          # 4 套流行钢琴风格预设
│   ├── engine.py           # 流行钢琴拟人化核心算法
│   ├── expression.py       # 句内强弱、段落轻重与左右手平衡
│   ├── pedal.py            # 流行钢琴自动延音踏板 (CC64) 算法
│   ├── sf2_renderer.py     # 纯 Python SF2 真钢琴采样解析与渲染器
│   ├── ai_director.py      # 本地智能分段 + 可选 AI 乐句导演
│   └── sample_midi.py      # 示例机械流行钢琴 MIDI 生成器
├── static/
│   ├── index.html          # 工作台页面
│   ├── styles.css          # 界面样式
│   └── app.js              # 钢琴卷帘绘图与 WebAudio 试听引擎
└── tests/
    └── test_humanizer.py   # 自动化测试套件
```

---

## 许可证

Copyright (C) 2026 Woody (xinxinbawoody-hue)

本软件按 [PolyForm Noncommercial License 1.0.0](LICENSE) 发布：**可以免费使用、修改和分享，但不能用于商业目的**。

- 转发本软件或你的修改版时，要附上许可证和里面的版权声明（`Required Notice` 那一行）。
- 想用于商业目的，请先联系作者取得许可。
- 软件按现状提供，不提供任何担保。

以上是方便阅读的说明，以 [LICENSE](LICENSE) 里的英文原文为准。提交 `9afcbe0` 曾按 GPL-3.0-or-later 公开，那个版本仍然可以按 GPL 使用；之后的版本按现在的许可证。

以下内容不归这个许可证管：

- **你的 MIDI 作品**：用本软件处理或导出的文件，版权仍然属于原来的作者。
- **音源**：`.sf2` 音源不包含在本软件里，使用时请遵守各音源自己的许可证。
- **第三方组件**：mido（MIT）、NumPy（BSD-3-Clause 等）、Requests（Apache-2.0）和它们的依赖，以及安装包里自带的 Python（PSF License），各自按原来的许可证发布。
