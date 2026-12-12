# 小番茄 · Little Focus

一个可以放在屏幕角落的 Windows 番茄钟。先定一轮总时长，再拖动滑块分配专注和休息时间。今日专注时长按实际走过的专注倒计时累计。

**[下载 Windows x64 版](https://github.com/liaowentiancai-bot/little-focus/releases/latest/download/LittleFocus-Windows-x64.zip)**　·　[版本记录与校验值](https://github.com/liaowentiancai-bot/little-focus/releases)

解压后双击 `LittleFocus.exe`。无需另装 Python，无需账号。Windows 版本未签名。

<p>
  <img src="docs/timer.png" width="300" alt="迷你窗口与今日专注累计" align="top">
  <img src="docs/duration.png" width="300" alt="使用预设或拖动滑块分配时间" align="top">
</p>

## 日常使用

1. 点击「时长」，选 25 + 5、45 + 15 或 50 + 10 立即应用。前一个数字为专注分钟数，后一个为休息分钟数。
2. 自定义时输入总时长（2–240 分钟），拖动圆点，再点「应用时长」。选中滑条后可用左右键微调，每段至少 1 分钟。Esc 取消。
3. 点击「开始专注」。专注结束后默认自动休息，休息结束后手动开始下一轮。「展开 → 设置」可调整自动休息、提示音和置顶。

「今日专注」不计暂停和休息。提前重置保留已用时间，跨午夜分别记入两天。「本次」只统计当前窗口完成的专注轮数。退出会结束正在进行的倒计时。

发行版把设置和累计记录保存在 `%LOCALAPPDATA%\LittleFocus` 下的 `settings.json` 和 `focus-history.json`。运行源码时两份文件保存在代码目录。正常退出会保存进度，意外中断可能损失最近约 10 秒的记录。

## 开发与打包

Windows 11 x64 上使用 Python 3.14 和 Tkinter 测试。源码运行仅需 Python 标准库。在项目根目录执行：

```powershell
python pomodoro.pyw
python test_timer.py -v
```

生成独立程序：

```powershell
python -m pip install pyinstaller==6.22.3
.\Build-Desktop.ps1
```

输出为 `release/LittleFocus.exe`。发布时一并保留 Python、Tcl/Tk 和 PyInstaller 的许可说明。项目代码采用 [MIT 许可证](LICENSE)。

另一个学习工具 · [小麦克](https://github.com/liaowentiancai-bot/little-mic) 用于口语录音与回听。
