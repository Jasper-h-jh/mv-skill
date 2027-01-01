# mv-skill · 像素风动态绘本音乐 MV 制作 Skill

一套可直接被豆包Agent加载的Skill（`SKILL.md` + references + 可运行脚本/模板），用于把一首歌做成像素风／插画风格的「动态绘本」MV：AI 关键帧 + 五帧过渡动画 + Ken Burns 运镜 + 歌词字幕，ffmpeg 渲染成 1920×1080@30fps 成片。

## 演示视频

《红豆》像素 MV · 帧动画版 v1，3 分 56 秒，本仓库工作流产出的真实成片。

[![《红豆》像素 MV 演示封面 — 点击在线播放](demo/poster.jpg)](https://jasper-h-jh.github.io/mv-skill/)

- 在线播放（带播放器与流程说明的介绍页）：**https://jasper-h-jh.github.io/mv-skill/**
- 直接下载演示文件：[`demo/hongdou-demo-720p.mp4`](demo/hongdou-demo-720p.mp4)（720p，约 16 MB）

> 说明：GitHub 的 Markdown 不支持内嵌播放 mp4，所以演示视频以上面的介绍页（GitHub Pages，内置播放器）承载；上方封面图可直接点击进入播放页。

## 产物形态

- 关键帧母版统一 2048×1152（16:9），像素风／插画风，深色描边、有限色板。
- 每个镜头五帧：`frame_m2 / frame_m1 / frame_00 / frame_p1 / frame_p2`，程序 smoothstep 交叉淡化，配合 Ken Burns 推拉摇移。
- ffmpeg 合成 1920×1080@30fps，h264 crf20 + aac 192k，时长对齐音频。

## 三条红线

1. 不做「强虚化背景 + 抠图 sprite 平移」，每个镜头必须是对应歌词/情节的完整叙事画面。
2. 重复副歌不复用旧关键帧换运镜，必须生成同画风同角色的全新场景、剧情递进。
3. 全片统一「前后帧过渡」路线，不混用图生视频片段。

## 工作流（8 步）

1. 需求接收：音频、歌词（LRC 最佳）、风格参考、画幅、时长；顺带探测 python / PIL / ffmpeg / 中文字体。
2. **主角形象先行**：据曲风情绪与歌词意象判断男女主形象 → 生成双人同框定调图与立绘 → 用户确认（第一闸门），确认结果固化为「角色圣经」。
3. 歌词时间轴与分镜：解析 LRC、按段落切分，输出 `镜头号 | 时间 | 歌词 | 画面 | 景别运镜 | KF`；前奏/间奏/尾奏设计连续微剧情。
4. 关键帧母版：先生成 3–5 张核心 KF 逐张验收，实传已验收形象作身份锚。
5. 五帧动画：以同一母版为唯一参考生成 4 张递进帧，`frame_00` 复制母版；先做 1 镜样片验收再分批并行。
6. 镜头表与引擎接入：改 `mv_shots.py` 的 `SHOTS`，动画帧目录名须等于 KF 文件名去 `.png`，引擎自动扫描。
7. 静帧验证：`python render_mv.py --stills "t1,t2,..."` 抽成片时间码目检，确认后再渲全片。
8. 渲染与交付：`python render_mv.py --video`，完成后 ffprobe 核验 + 成片抽帧复验，版本递增不覆盖旧版。

## 目录结构

```text
mv-skill/
├─ index.html                   # 介绍页（GitHub Pages，内置演示视频播放器）
├─ demo/
│  ├─ hongdou-demo-720p.mp4     # 演示成片《红豆》720p
│  └─ poster.jpg                # 演示封面
├─ SKILL.md                     # Skill 主文件（含完整流程与规则速查）
├─ references/
│  ├─ workflow.md               # 阶段细则、提问清单、验收与备份规范
│  ├─ storyboard.md             # LRC 解析、分镜表字段、微剧情与运镜词汇
│  ├─ image-prompts.md          # 形象判断、角色锚定、母版/五帧 prompt 模板
│  ├─ render-engine.md          # render_mv.py 架构、混合与缓存、ffmpeg 排错
│  └─ lessons.md                # v6–v10 实战踩坑全集
├─ scripts/
│  └─ make_clip.py              # 五帧目录 → 2.9s 样片 + 五帧对比图
└─ assets/templates/
   ├─ mv_shots.py               # 真实验证过的镜头表模板
   └─ render_mv.py              # 真实验证过的渲染引擎
```

## 快速使用

```bash
# 单镜样片：输入含 frame_m2/m1/00/p1/p2 的目录
python scripts/make_clip.py "MV/帧动画/KF01_初遇"

# 渲染：复制模板后改路径 / KF / 歌词 / 文字
python render_mv.py --stills "6,24,52"   # 抽静帧验证
python render_mv.py --video             # 渲全片
```

## 依赖

Python 3（PIL、numpy）、ffmpeg/ffprobe、中文字体（`simhei.ttf`、`STKAITI.TTF`）。

## 安装为 Skill

把本仓库放入 Agent 的 skills 目录，例如：

- 项目级：`<workspace>/.user_skills/mv-skill`
- 用户级：`~/.agents/skills/mv-skill`

之后提及「像素风 MV / 歌词分镜 / 动态绘本」即可命中该 Skill。
