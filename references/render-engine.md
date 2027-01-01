# 渲染引擎说明（render_mv.py + mv_shots.py）

`assets/templates/` 内是本流程验证过的 v10 真实工程（《一笑倾城》48 镜、40 张 KF、31 个动画目录）。新项目**复制后改造**，不要直接在模板上覆盖旧项目文件。

## 1. 文件职责

| 文件 | 职责 | 新项目改造点 |
|---|---|---|
| `mv_shots.py` | `SHOTS` 镜头表、`FXA/FXB` 特效组常量；`S()/F()/A()` 辅助函数 | 整体替换为新分镜；删除不用的 sprite/特效引用 |
| `render_mv.py` | 路径配置、LRC 解析、KF/动画扫描、帧混合、Ken Burns、字幕与文字层、ffmpeg 管道、CLI | 改顶部路径/时长/输出/ffmpeg/字体；按新片改片头片尾文案与时间 |
| `lyrics.lrc` | 权威歌词时间轴 | 替换为新歌 LRC |
| `关键帧/KFnn_*.png` | 母版 2048×1152 | 新素材 |
| `帧动画/<KF主名>/` | 五帧＋样片＋对比图 | 新素材；目录名必须等于 KF 文件名去 `.png` |

## 2. 顶部必改配置（render_mv.py）

```python
MV = Path(r"<项目根>\MV")
ENG = MV / "合成工程"
KF_DIR = MV / "关键帧"
FRAME_DIR = MV / "sprite素材" / "单帧"   # 仅在使用 actors sprite 时需要
LRC = ENG / "lyrics.lrc"
AUDIO = MV / "<歌名>.mp3"
OUT = MV / "<歌名>_像素MV_vN.mp4"        # 每版递增，勿覆盖旧片
FFMPEG = r"<ffmpeg.exe 绝对路径>"         # 见下方定位
W, H, FPS = 1920, 1080, 30
DURATION = 231.91                        # ffprobe 实测音频时长
BW, BH = 2560, 1440                      # Ken Burns 运动底图（≥母版尺寸）
FONT_SUB = r"C:\Windows\Fonts\simhei.ttf"
FONT_TITLE = r"C:\Windows\Fonts\STKAITI.TTF"  # 缺失自动回退 simhei
```

ffmpeg 定位（PowerShell）：`Get-Command ffmpeg`；失败时 Glob
`C:\Users\<用户>\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg*\**\bin\ffmpeg.exe`，
同目录有 ffprobe.exe。脚本内也保留了 `shutil.which` 与 WinGet glob 回退。

## 3. KF 注册与动画自动扫描

- `KF_FILES = {"KF01": "KF01_古城晨景.png", ...}`：**每张母版必须注册**，否则 `get_bg` 找不到。
- 动画目录自动发现，无需改扫描代码：

```python
KF_NAME2KEY = {v[:-4]: k for k, v in KF_FILES.items()}   # 文件名去 .png → KF 键
# 遍历 帧动画/*/：是目录、含 frame_m2.png、目录名 ∈ KF_NAME2KEY
# → ANIM_DIR2KEY[key] = 目录名；ANIM_KEYS = 键集合
```

- 因此帧目录名必须与 `KF_FILES` 值去掉 `.png` **完全一致**（如 `KF24_长桥夜灯`），且至少有 `frame_m2.png`。
- 帧图统一缩放到 `BW×BH`（2560×1440，BILINEAR）；`ANIM_CACHE` 为 OrderedDict LRU，`ANIM_CACHE_MAX=24`，避免全片重复解码。
- 旧版/废弃帧目录必须移出 `帧动画/` 扫描根（移到 `MV/备份/`），否则会被当成动画键。

## 4. 五帧混合与 anim_cycle

`get_anim_base(key, u)`：把 `u∈[0,1]` 映射到 5 个节点（0/.25/.5/.75/1，对应 m2/m1/00/p1/p2），相邻帧用 `smoothstep`（`t*t*(3-2t)`）交叉淡化。

`render_scene` 中的播放节奏：

```python
if key in ANIM_KEYS:
    cycle = shot.get("anim_cycle")
    u = clamp(lt / cycle) if cycle else p     # 有 cycle：播完钳在末帧停留
    base = get_anim_base(key, u)
else:
    base = get_bg(key, shot.get("blur", 0))
canvas = kenburns(base, shot, p)              # 注意：运镜始终按整镜进度 p
```

- 不设 `anim_cycle`：五帧在整个镜头时长内均匀播放一次（适合 3.5–4.5s 短镜）。
- 设 `anim_cycle=3.2`：动作 3.2s 播完后停在 p2 末帧，剩余时间由 Ken Burns 缓慢推进（适合 7s 以上长片头/长镜，避免动作被拉长或循环突兀）。
- 动画混合与 Ken Burns 是两层：先得到该时刻的动画底图，再对底图做裁切缩放。

## 5. Ken Burns 与图层顺序

`kenburns(base, shot, p)`：按 `z0→z1` 缩放、`px0→px1/py0→py1` 平移，从 `BW×BH` 底图裁切后缩回 1920×1080。平移量是归一化值（±1 为满幅），日常用 ±0.1–0.3；**不要为了“动感”加大幅随机偏移（即已删除的 shake）**。

`render_scene` 图层顺序（从下到上）：

1. 动画底图或静态 KF（`get_anim_base` / `get_bg`，可带 blur）；
2. Ken Burns 裁切；
3. `tint` 全屏色调（`Image.alpha_composite`）；
4. 底部字幕渐变 `BOTTOM_GRAD`（保证字幕可读）；
5. `actors` sprite 组（旧路线，本项目多为空；含落地阴影、move/move_y、flip、alpha、frame/fps/once）；
6. `fx` 黑底特效层（`ImageChops.screen` 滤色混合，黑底自然消失；`frame=N` 指定独立特效类型，不循环）；
7. `paper` 宣纸覆盖层（特殊镜头）；
8. `fade_in/fade_out` 黑场、`flash` 命中白闪。

`render_frame` 在场景层之后处理 `xfade`（仅混合前后两镜**场景层**，字幕与全局文字保持清晰），再依次叠加：

```text
draw_subtitle → draw_intro → draw_credits → draw_endcard
```

## 6. 字幕与全局文字

- LRC：`parse_lrc()` 正则 `\[mm:ss.xx\]文本`；`LYRICS` 过滤 `t>=30`、非空、非 `♪`（新项目按需要改过滤阈值）。
- 每句结束时间 `lyric_end(i)` = 下一条 LRC 行时间，最后一句取 `DURATION`。
- 字幕样式：simhei 46px、白色填充、`stroke_width=4`、`stroke_fill=(42,30,34)`、位置 `y=982`，图层按文本缓存（`SUB_CACHE`）。
- 全局文字层（改文案/时间直接改函数；**删除文字要同时删函数内绘制与 `render_frame` 中的调用**，再 grep 确认）：
  - `draw_intro`：主标题 150px 金色 `(244,214,140)` y=280，1.0–8.0s；副标题 38px y=500，4.33–8.0s。
  - `draw_credits`：顶部半透明面板＋作词/作曲/演唱，40px y=88，9.5–20.6s。
  - `draw_endcard`：片尾主标题 132px y=196，t≥223.2s（本项目已删除“红衣女刀客 × 白衣琴师”副标题，勿恢复）。
  - `text_layer()` 支持描边与字体回退；`with_alpha()` 做淡入淡出。

## 7. CLI、编码与核验

```powershell
# 抽静帧（输出到 ENG\still_<秒>.png），渲染全片前必做
python render_mv.py --stills "10.0,55.5,149.5,197.0,226.5"

# 渲染全片（建议后台任务；231.91s/6957 帧约 6–7 分钟，取决于机器）
python render_mv.py --video
```

- 视频管道：rawvideo rgb24 → ffmpeg：`libx264 -preset medium -crf 20 -pix_fmt yuv420p`，音频 `aac -b:a 192k`，`-t DURATION` 对齐时长，`+faststart`；日志写 `ENG/ffmpeg.log`，rc≠0 时打印末尾 3000 字符。
- 完成后核验：

```powershell
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate,codec_type -of default=noprint_wrappers=1 "<OUT.mp4>"
# 成片抽帧（不是引擎 stills）
ffmpeg -y -ss 197.0 -i "<OUT.mp4>" -frames:v 1 "check_197.png"
```

- 期望：duration 与音频一致（±0.1s）、1920×1080、30/1 fps、h264 视频＋aac 音频；抽 4–5 帧 Read 目检改动点与结尾。

## 8. 常见问题排错

| 现象 | 原因/处理 |
|---|---|
| `FileNotFoundError: ffmpeg` | 改 `FFMPEG` 绝对路径，或用 WinGet Glob 重新定位；`Get-Command ffmpeg` |
| 新帧目录不生效/动画不播放 | 目录名与 `KF_FILES` 值去 `.png` 不一致；缺 `frame_m2.png`；目录仍在扫描根但未注册 KF；重启进程（扫描在启动时） |
| 镜头里仍是旧母版/旧帧 | 旧目录未移出扫描根、`KF_FILES` 指向旧文件名；检查 `ANIM_KEYS`（可在启动时 print） |
| 画面“抽搐/抖动” | 残留 shake 随机偏移分支（v9 已全删，grep `shake` 应为 0）；或 `px` 平移幅度过大、AI 帧差异过大。收敛 px、减小帧间动作、必要时改用静态母版＋Ken Burns |
| 帧间闪烁/角色漂移 | AI 重绘动作过大；重做帧并加强锁定段；降低 `anim_cycle` 外的播放速度无济于事，根本在素材一致性 |
| 字幕时间错位 | 检查 LRC 时间码与 `lyric_end`；过滤阈值 `t>=30` 是否误删前奏后首句；编码保存为 UTF-8 |
| 中文乱码/豆腐块 | 字体路径失效；确认 `C:\Windows\Fonts\simhei.ttf` 存在，或改 `FONT_SUB` 为其他中文字体 |
| 渲染慢/内存高 | 调小 `ANIM_CACHE_MAX`、确认 `BG_CACHE` 与帧缩放；`--stills` 先验证再全片；后台运行避免超时 |
| ffmpeg rc≠0 | 读 `ffmpeg.log` 末尾；常见为磁盘空间、输出文件被占用（关闭播放器）、`-t` 与音频流冲突 |
| 成片与音频不等长 | `DURATION` 必须等于 ffprobe 音频时长；`n_frames=round(DURATION*FPS)` 与 `-t` 保持一致 |

## 9. 模板复用清单

复制 `assets/templates/` 两个 py 到新项目 `合成工程/` 后：

1. 改顶部全部路径、`DURATION`、`OUT`、`FFMPEG`、字体；
2. 用新分镜整体替换 `mv_shots.py`（可保留 `S/F/A` 辅助函数与特效常量结构）；
3. 替换 `KF_FILES`、LRC、片头片尾文字与时间；
4. 删除本项目残留的 sprite `FRAME_DIR`/actors 依赖（若不用），或保留机制供后续扩展；
5. 先 `--stills` 抽帧，再 `--video`。
