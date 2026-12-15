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
   - **无损写回原轨**：只修改音符力度（`velocity`），完整保留原曲所有音轨、踩踏板（CC64）、曲速（BPM）、拍号与音符时值。

2. **可选 AI 乐句导演（支持接入大模型，不填也能用）**
   - 不填 API Key 时，默认使用内置**本地智能分段分析**，根据每小节音符密度和音域自动识别前奏、主歌、副歌与尾奏。
   - 如果你有 DeepSeek / OpenAI / 本地 Ollama 等兼容 OpenAI 格式的接口，在界面底部展开 `AI 乐句导演` 填入 Key 与演奏情绪要求，即可由 AI 先理解曲式结构再指挥力度编排。

3. **网页可视化与 A/B 实时对比试听**
   - 双层联动画布：**钢琴卷帘窗（Piano Roll）** + **逐音符原版/拟人力度柱状图对比**。
   - 内置 WebAudio 钢琴音色，播放过程中可随时点按切换「拟人化版」与「原版对比」。
   - 自带「载入示例曲目（机械固定力度 90）」按钮，打开即试听效果。

---

## 快速开始

### 方式一：双击一键启动（推荐新手）
直接双击项目目录里的 **`start.bat`**，会自动启动本地服务并在浏览器打开：
`http://127.0.0.1:8765`

### 方式二：终端启动 Web 工作台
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
├── requirements.txt        # Python 依赖清单
├── humanizer/
│   ├── midi_io.py          # MIDI 解析、节拍/时间映射与无损写回
│   ├── presets.py          # 4 套流行钢琴风格预设
│   ├── engine.py           # 流行钢琴拟人化核心算法
│   ├── ai_director.py      # 本地智能分段 + 可选 AI 乐句导演
│   └── sample_midi.py      # 示例机械流行钢琴 MIDI 生成器
├── static/
│   ├── index.html          # 工作台页面
│   ├── styles.css          # 界面样式
│   └── app.js              # 钢琴卷帘绘图与 WebAudio 试听引擎
└── tests/
    └── test_humanizer.py   # 自动化测试套件
```
