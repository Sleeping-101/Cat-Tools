# Cat Tools 🐱

Windows 多功能格式转换工具箱：自动识别并解密各平台加密音频（网易云 / 酷狗 / QQ / 酷我 / 虾米）并转换成 MP3（或保持原始无损格式）；支持视频格式转换与提取音频、图片格式转换；还能粘贴 B 站视频分享链接，下载含声音的完整视频（或仅提取音频转 MP3）。图形界面 + 命令行双模式，音频解密纯离线，转换保留原封面与标题 / 艺术家 / 专辑等标签。

当前版本：**V1.0** · 作者：Sleeping · 许可证：[MIT](LICENSE)

## 下载

👉 **[Releases 页面下载](https://github.com/Sleeping-101/Cat-Tools/releases/latest)**（`Cat-Tools-win-x64.exe`，Windows 安装程序，双击运行后按提示安装即可，无需安装 Python）

> 安装程序会把主程序、转码引擎 `ffmpeg.exe` 与运行库 `_internal\` 一并安装到同一目录，请勿单独删除其中任何文件。
> 安装程序与 PyInstaller 打包的主程序可能被杀毒软件误报，添加信任即可。

## V1.0 更新

- 🎉 新增 **B 站视频下载**：粘贴分享链接 / b23 短链 / BV 号，可下载**含声音的完整视频**（MP4 / MKV，可选清晰度），或仅**提取音频 MP3**。
- 🔧 修复 **QQ 音乐 STag 加密文件**（文件名形如 `xxx.mgg2.flac` / `xxx.mflac0.flac`）被误判为普通音频而转换失败的问题；现可正确识别，粘贴 VIP Cookie 后从 QQ 音乐服务器拉取最高可用音质并解密转 MP3（需联网 + VIP）。
- ✂️ **移除文档转换功能**（PDF / Word / Excel 等），程序体积大幅精简。
- 🖌️ 修复「支持的格式」页文字被滚动条遮挡 / 截断的问题。

## 功能总览

左侧分类栏共 **音频 / 视频 / 图片 / B站** 四类，按扩展名自动识别：

- 🎵 **音频**：网易云 / 酷狗 / QQ 音乐 / 酷我 / 虾米加密音频解密转换 + 通用音频转码，MP3 或保持原始格式，保留封面与标签。
- 🎬 **视频**：MP4 / MKV / AVI / MOV / WebM / GIF 等格式互转，支持 M3U8 流，可从视频提取音频为 MP3；高 / 标准 / 小体积三档质量。
- 🖼️ **图片**：PNG / JPG / WebP / BMP / GIF / TIFF / ICO 互转，压缩质量可调（1–100）。
- 📺 **B站**：粘贴视频分享链接（`bilibili.com/video/BV…` 或 `b23.tv` 短链）或 BV / av 号，两种模式：**下载视频**（含声音的完整视频，可选 MP4 / MKV 与清晰度）或**提取音频 MP3**（需联网）。

## 支持的格式

| 平台 | 格式 |
| --- | --- |
| 网易云音乐 | `.ncm`（自动写标签并嵌入封面）、`.uc`（PC 缓存） |
| 酷狗音乐 | `.kgg`（v5 加密，需本机密钥库）、`.kgm`、`.kgma`、`.vpr` |
| 酷我音乐 | `.kwm` |
| 虾米音乐 | `.xm` |
| QQ 音乐 | 经典 `.qmc0/.qmcflac/.qmcogg/.tkm/.bkc*` 等；新加密 `.mflac*/.mgg*/.mmp4/.qqma` 等；STag 变体 `.mgg2.flac/.mflac0.flac` 等（需 VIP Cookie 联网）；直通 `.tm0/.tm3`（MP3）、`.tm2/.tm6`（M4A） |
| 通用音频 | `.mp3 .flac .wav .ogg .opus .m4a .aac .wma .ape .aiff .amr` 等 |

完整清单见程序内「格式」页，悬停行首「?」查看该平台全部格式。

### 视频 / 图片

| 分类 | 输入 | 输出 |
| --- | --- | --- |
| 视频 | `.mp4 .mkv .avi .mov .wmv .flv .webm .m4v .mpg .mpeg .ts .m2ts .3gp .rmvb .rm .vob .f4v`、`.m3u8/.m3u` 流 | MP4 / MKV / AVI / MOV / WebM / GIF / MP3（提取音频） |
| 图片 | `.png .jpg .jpeg .webp .bmp .gif .tif .tiff .ico` | PNG / JPG / WebP / BMP / GIF / TIFF / ICO |

## 图形界面

1. 双击 `Cat Tools.exe`，默认进入「转换」页。
2. 点「添加文件」/「添加文件夹」（递归扫描），或直接把文件 / 文件夹拖进窗口任意位置。
3. 右侧面板选择输出目录（默认 = 程序目录下的 `download` 文件夹，可随时改为其他文件夹，每次修改立即生效）、输出格式（MP3 / 保持原始）、质量（32k~320k 或 VBR）、采样率。选项随分类变化：视频 / 图片 / B站各有对应的输出格式与质量设置。
4. 点「开始转换」，列表显示状态与进度，下方是日志。也可把文件拖到 exe 图标上转换。

快捷键：`Ctrl+O` 添加文件 / `Ctrl+Shift+O` 添加文件夹 / `Ctrl+Enter` 开始 / `Delete` 移除选中 / `Ctrl+L` 清空 / `Esc` 取消 / `Ctrl+,` 设置 / `Ctrl+1~4` 切页。

「设置 → 外观」可切换 5 套主题色：紫罗兰（默认）、海盐蓝、樱花粉、森林绿、午夜蓝；标题栏染色使用 Windows 11 DWM 接口（Win10 保持系统默认）。

## 命令行

```bat
"Cat Tools.exe" 文件1 文件2 目录 ... -o 输出目录 -b 320k
"Cat Tools.exe" "https://www.bilibili.com/video/BV1xx411c7mD" --category bili --bili-mode video
```

| 参数 | 说明 |
| --- | --- |
| `-o, --output` | 输出目录（默认: 程序目录下的 `download` 文件夹） |
| `-b, --bitrate` | `320k / 256k / 192k / 128k / "vbr v0" / "vbr v2"` |
| `--keep-format` | 保持原始格式输出，不转 MP3 |
| `--category` | 转换分类：`audio / video / image / bili`（默认 `audio`） |
| `--video-format` | 视频输出格式（默认 `mp4`，可选 `mkv / avi / mov / webm / gif / mp3`） |
| `--video-quality` | 视频 / B站质量：`high / standard / small`（默认 `standard`） |
| `--bili-mode` | B站模式：`video` = 完整视频 / `audio` = 提取音频 MP3（默认 `video`） |
| `--image-format` | 图片输出格式（默认 `png`） |
| `--kgmusic-db` | 指定 KGMusicV3.db 路径 |
| `--kgg-key` | 指定 kgg.key 密钥文件 |
| `--cookie` | QQ 音乐 Cookie（musicex / STag 文件需要） |
| `--ekey` | 手动 QMCv2 ekey |
| `--keep-decrypted` | 同时保留解密出的原始音频 |
| `--overwrite` | 覆盖已存在的输出文件 |
| `--silent` | 静默模式（无完成弹窗，供脚本调用） |

## 各平台解密条件（重要）

- **酷狗 `.kgg`**：需本机密钥库 `C:\Users\<用户名>\AppData\Roaming\KuGou8\KGMusicV3.db`，程序自动读取。提示缺密钥时，先在酷狗客户端完整播放一次该歌曲再转换；也可在「设置 → 密钥」手动指定 `KGMusicV3.db` 或 `kgg.key`。
- **`.kgm/.kgma/.vpr`、`.ncm/.uc`、`.kwm`、`.xm`**：无需密钥，直接转换。
- **QQ 音乐**：多数文件密钥内嵌，直接转换；以下两类需在「设置 → 密钥 → QQ 音乐 Cookie」粘贴 VIP 账号 Cookie 在线取密钥：
  - 尾部带 musicex 标记的新版客户端文件；
  - **STag 加密文件**（文件名常形如 `xxx.mgg2.flac` / `xxx.mflac0.flac`）：文件内不含密钥且密钥与当初下载会话绑定，无法离线解开；程序会凭 VIP Cookie 从服务器重新拉取最高可用音质（通常 320k）的音频并解密转 MP3（需联网 + VIP）。未提供 Cookie 时给出明确提示而非乱码报错。
- 网易云 `.uc!`（分块缓存）暂不支持，请用完整的 `.uc` 文件。

## 封面与标签

- 优先保留源音频内嵌封面与标签；缺少时按「歌手 - 歌名」文件名补写。
- 网易云 `.ncm` 的封面与标签来自文件内元数据，自动嵌入。
- 酷狗解密音频若无内嵌封面，会按专辑名到本地封面缓存（`%APPDATA%\KuGou8\ImagesCache\AlbumImg`）找回并嵌入。

## B 站视频下载

1. 左侧切到「B站」分类，粘贴视频分享链接（`bilibili.com/video/BV…` 或 `b23.tv` 短链），也可以直接输入 BV / av 号，点「添加到列表」。
2. 右侧选择「下载模式」：
   - **下载视频**：含声音的完整视频，可选视频格式（MP4 / MKV 等）与质量（高 / 标准 / 小体积）。匿名通常最高 1080P，登录 Cookie 可获更高清晰度。
   - **提取音频 MP3**：仅声音，按所选比特率转 MP3，写入视频标题与 UP 主名称标签。
3. 点「开始转换」，结果默认保存到 `download` 文件夹。
4. 命令行：`"Cat Tools.exe" "视频链接或BV号" --category bili --bili-mode video`。
5. 此功能需要联网；请仅下载你有权使用的内容，尊重 UP 主版权。

## 从源码运行 / 打包

源码为 Python 3.12 + tkinter，依赖见 [requirements.txt](requirements.txt)：

```bat
pip install -r requirements.txt
set PYTHONPATH=src
python app.py            :: 图形界面；带文件参数则走命令行模式
```

打包（Windows，PyInstaller）：

```bat
pip install pyinstaller
pyinstaller CatTools.spec
```

产物在 `dist\Cat Tools\`。将 `ffmpeg.exe` 复制到主程序同目录；可选运行 `python tools\slim_dist.py` 精简体积（需自备 `tools\upx.exe`）。安装程序使用 Inno Setup 编译（向导式安装、可自定义安装路径）。

更多细节见 [使用说明.txt](使用说明.txt) 与 [酷狗网易云QQ转格式教程.txt](酷狗网易云QQ转格式教程.txt)。

## 致谢

解密算法基于 [unlock-music](https://github.com/unlock-music/unlock-music) 与 [OpenConverter](https://github.com/nailong-hub/OpenConverter) 的公开研究，本仓库为其 Python 实现；转码使用 [FFmpeg](https://ffmpeg.org/)；窗口内拖拽基于 [windnd](https://github.com/pynickle/windnd)（Windows `WM_DROPFILES`）。

## 免责声明

本项目仅供个人学习研究及处理**自己合法拥有或有权使用**的音频、视频、图片等内容使用，请尊重各平台服务条款（包括哔哩哔哩）与版权法律，勿用于侵权用途。
