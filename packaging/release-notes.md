## Windows 怎么使用
1. 在下面的 Assets 里点 **`PianoMidiHumanizer.zip`** 下载。不需要安装 Python，只支持 64 位 Windows 10 / 11。
2. 右键压缩包 →「全部解压缩」。一定要先解压，不能在压缩包里直接打开。
3. 双击解压出来的 **`start.bat`**，等几秒，浏览器会自动打开软件页面。
4. 如果弹出「The publisher could not be verified / 无法验证发布者」，点「Run / 运行」。这是因为 `start.bat` 没有数字签名。如果杀毒软件提示发现病毒或威胁，请不要继续，并告诉作者。
5. 使用期间不要关闭黑色窗口，关掉它就会退出软件。

## Mac 怎么使用
1. 点左上角苹果菜单 →「关于本机」看芯片，在下面的 Assets 里下载对应的文件，不需要安装 Python：
   - 写着 Apple M1、M2、M3 等（macOS 11 及以上）：**`PianoMidiHumanizer-Mac.zip`**
   - 写着 Intel（macOS 10.15 及以上）：**`PianoMidiHumanizer-Mac-Intel.zip`**
2. 双击解压，把 `PianoMidiHumanizer` 拖到「应用程序」文件夹，再双击打开。
3. 第一次会提示无法验证，点「完成」，然后打开「系统设置 → 隐私与安全性」，往下找到「仍要打开」并点击，再次弹出提示时点「打开」。这是因为软件没有经过苹果的付费认证。如果提示的是「包含恶意软件」，请不要继续，并告诉作者。
4. 浏览器会自动打开软件页面。使用期间不要关闭写着「软件正在运行」的小窗口，关掉它就会退出软件。

## 真钢琴音色（可选）
软件自带简单音色。想要真钢琴音色，可以下载免费的 [Salamander Grand Piano](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html)（SF2 版本，作者 Alexander Holm，CC BY 3.0），解压（Windows 可以用 [7-Zip](https://www.7-zip.org/)，Mac 双击即可）后在「钢琴音源」里填入 `.sf2` 文件的完整路径，再点「加载」。

## 许可证
可以免费使用、修改和分享，但不能用于商业目的，详见 [PolyForm Noncommercial License 1.0.0](https://github.com/xinxinbawoody-hue/piano-midi-humanizer/blob/main/LICENSE)。Copyright (C) 2026 Woody (xinxinbawoody-hue)
