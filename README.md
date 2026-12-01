# SnapFrame —— 置顶红框连续截图工具

红色框 = 要截屏的区域，永远压在最上层，不会被别的软件盖住；白按钮 = 截图。
每按一次「截屏」，就把红框内部那块画面存成一张 PNG，同一个区域可以反复截、连续截。

## 快速上手

1. 双击 `SnapFrame.exe`。
2. 屏幕变暗，按住鼠标左键拖出一个矩形，松手 —— 这块就是以后的截屏区域。
3. 红框出现。想微调就拖四条边 / 四个角，或拖白色按钮条整体移动；确认好了点「固定」。
4. 每点一次「截屏」，红框内部就存一张图。
5. 点「×」退出（红框内部不挡鼠标，可以一边用下面的软件一边截）。

## 按钮说明

| 按钮 | 作用 |
| --- | --- |
| 截屏 | 把红框内部区域存成一张 PNG |
| 固定 / 解除固定 | 锁定红框位置和大小。锁定后四条边也不再吃鼠标点击，全部穿透到下层软件 |
| 000 | 今天已经截了多少张（每存一张递增） |
| × | 退出程序 |

## 截图保存在哪

```
SnapFrame.exe 同目录\
  screenshots\
    2026-12-01\
      001.png
      002.png
    snapframe.log        ← 运行日志，出问题时看这里
```

- 文件夹按日期分（`YYYY-MM-DD`），第二天自动新建。
- 文件名按序号递增，从 `001.png` 开始，续着已有的最大值往后数。
- 如果程序目录不可写，会自动改存到 `图片\SnapFrame\`。

## 调整区域（未固定时）

- 拖**红框的四条边**：只改那一条边的位置（改宽 / 改高）。
- 拖**四个角的小方块**：同时改横向和纵向。
- 拖**白色按钮条**：整个可见区域一起平移。

## 命令行参数（可选，一般用不到）

```
SnapFrame.exe --rect 300,200,700,500     直接使用这个区域（跳过手画框选）
SnapFrame.exe --shots 3                  连拍 3 张后自动退出
SnapFrame.exe --out D:\pics              改变截图根目录
```

## 关于"不能被覆盖"

红框是独立的置顶（TOPMOST）窗口，并且每 0.8 秒重新声明一次置顶优先级，所以普通软件抢不过它。
叠加的悬浮窗、提示气泡也一样会被压下去。

需要知道的边界：

- **截图内容是"此刻屏幕上该区域显示的像素"**。红框本身永远置顶可见，但红框底下的画面仍然属于别的软件 —— 如果那个软件被拖走或被别的窗口盖住，截到的就是当前实际显示的内容。想让某个软件的窗口常驻不被盖，要把它自己也设为置顶。
- 全屏独占的游戏、以及以管理员权限运行的程序，Windows 会限制它们与置顶窗口的层级关系，可能压住红框。

## 目录结构

```
SnapFrame\
  SnapFrame.exe      ← 交付程序（单文件，无需 Python）
  snapframe.py       ← 源码
  icon.ico           ← exe 图标（由 icon.png 生成）
  icon.png           ← 图标原图
  build.bat          ← 一键重新打包
  vendor\            ← PyInstaller 及依赖（重建时才需要）
  tools\             ← 自检 / 端到端测试 / 依赖下载脚本
  screenshots\       ← 运行时自动生成
  SnapFrame_runtime\ ← 运行时自动生成，exe 的解压缓存（内容退出后自动清空，可删）
```

## 启动时报错怎么办

| 弹窗内容 | 原因 | 处理 |
| --- | --- | --- |
| `Could not create temporary directory!` | 老版本把自身解压到 `%TEMP%`，而这个目录被系统/安全软件/受限账户拦住 | 已修复：本版改为解压到 **exe 同级的 `SnapFrame_runtime`**，不再碰 `%TEMP%` |
| `LOADER: failed to create runtime-tmpdir path ... CreateDirectory: 拒绝访问` | exe 所在目录不可写（放进 `Program Files`、只读盘、被杀软锁住的目录等） | 把 `SnapFrame.exe` 复制到桌面 / 文档等可写目录再双击 |
| `Failed to execute script 'snapframe'` | 极少数情况下的运行时异常 | 看 exe 同级 `screenshots\snapframe.log` 末尾的堆栈 |

> `SnapFrame_runtime` 是单文件 exe 运行时的解压缓存，程序退出后里面的 `_MEI*` 目录会自动删除，留下的空文件夹可以直接删掉，下次启动会重新创建。

## 改参数 / 重新打包

参数都在 `snapframe.py` 文件顶部：

```python
BORDER_W = 3              # 红框线宽
COLOR_FRAME = "#FF0000"   # 红框颜色
HANDLE_SIZE = 12          # 四角拖拽柄大小
CAPTURE_LAYERED = True    # 截图是否包含分层窗口（更贴近肉眼所见）
```

换图标：替换 `icon.png` 后重新生成 `icon.ico`，再双击 `build.bat`。

```bat
python -c "from PIL import Image; Image.open('icon.png').convert('RGBA').save('icon.ico', format='ICO', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])"
```

重新打包：双击 `build.bat`（首次运行会自动把 PyInstaller 下载到 `vendor\`，之后走缓存）。

## 验证脚本

| 脚本 | 用途 |
| --- | --- |
| `python snapframe.py --selftest` | 自检 DPI 感知、坐标映射、分层窗口是否可见可截 |
| `python tools\check_overlay.py` | 确认框选遮罩是全屏、可见、置顶窗口（不模拟鼠标） |
| `python tools\e2e_test.py` | 全自动端到端测试：拖拽框选 → 截图 → 校验像素 → 固定 → 点击穿透 → 退出（**会模拟鼠标，跑之前别动电脑**） |
| `python tools\e2e_test.py 路径\SnapFrame.exe` | 同上，但测的是打包后的 exe |

## 已完成验证（2026-12-01，本机 1920×1080 / 100% 缩放）

- 端到端 15 项检查全部通过：红框四边与角柄显示正确、白色按钮条出现、截图尺寸 500×400 与拖拽区域一致、截图内容与下层窗口像素完全一致、截图不含红框像素、点「固定」后角柄消失、红框内部点击穿透到下层窗口、点「×」进程正常退出。
- exe 版本：单文件启动正常、`--rect --shots 3` 连拍 3 张 400×300 全部落盘、目录结构与命名符合预期、正常退出。
- DPI：进程声明为 per-monitor 感知，Tk 坐标与屏幕物理像素 1:1；分层（点击穿透）窗口在截图中可见。
- 启动环境（复现并解决"启动报错"）：本机在 `TEMP` 正常、`TEMP` 指向不存在目录、工作目录不是 exe 所在目录这三种情况下各启动一次，修复前前两者均弹 `Could not create temporary directory!`，改用 `--runtime-tmpdir SnapFrame_runtime` 后三种全部正常出图、退出后解压缓存自动清空；`%LOCALAPPDATA%` 下创建缓存目录会被系统拒绝（`CreateDirectory: 拒绝访问`），所以不能把解压目录放到用户目录。