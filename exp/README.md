# exp/ · v2 方案的实验与 Demo（不属于产品代码）

这里的东西**不参与** `app/` 的依赖白名单与测试门禁（`tools/gate.py` 只扫 `app/` 与 `tools/`）。
它们是为了回答一个问题：**「同一模型、同一批样本下，抽帧策略到底省多少、准多少？」**

结论写在 [`docs/research/v2-pose-bench.md`](../docs/research/v2-pose-bench.md)，
架构写在 [`docs/research/V2-PLAN.md`](../docs/research/V2-PLAN.md)。

## 目录

| 路径 | 是什么 |
|---|---|
| `fetch.py` | 拉取候选分P片段（只用公开接口，与产品同一条路） |
| `pose.py` | MediaPipe Pose Landmarker 封装 + 姿态描述子 + 距离 |
| `bench.py` | 6 种送图策略（U/U8/S/P/R/R2）→ 送图 → 记录 usage/延迟 |
| `metrics.py` | 用人工标注的 36 个点评「证据覆盖 / 门控可靠性 / 成本」 |
| `labels.py` | 生成人工标注用的样本表（`labels/sheet.jpg`） |
| `pairs.py` | 同姿/近姿/不同姿 配对判定 + 「裁切送图」对照 |
| `demo_build.py` | 用真实摄入结果生成 `demo/index.html` |
| `ref_snapshot.py` · `ref_merge.py` · `ref_print.py` | 抓 GitHub 快照、并入、打印，用来维护 [REFERENCE-LIBRARY.md](../docs/research/REFERENCE-LIBRARY.md) |
| `labels/labels.json` | **人工标注**：D=现场示范 / P=样张姿势 / T=非证据 |
| `bench/*.json` | 每种策略的逐帧结果与汇总 |
| `metrics.json` · `pairs.json` | 汇总指标 |
| `vlm_cache.jsonl` | **每一次视觉调用的原始记录**（含 usage、延迟、模型名） |
| `demo/` | 可回跳的证据 Demo（静态 HTML，图片/视频指向本机服务） |
| `backup/` | 摄入前的 `yishi.db` / `state.json` 备份 |

## 复现

```powershell
# 1) 实验环境（隔离在 exp/v3，不污染项目依赖）
python -m pip install --target exp/v3 mediapipe
# 模型必须放纯英文路径（Windows 上 MediaPipe 打不开中文路径）
copy exp\models\*.task %USERPROFILE%\yishi-exp-models\

# 2) 真实摄入（产品流水线，不改一行代码）
python app\server.py --port 8912
#    POST /api/resources  {url, page, seconds}

# 3) 三条命令跑完实验
$env:PYTHONPATH="exp/v3;exp"
python exp\bench.py --rids res_817859d40e res_dd92c1ea01 res_00df447592 res_e99105d1d5
python exp\labels.py; python exp\metrics.py; python exp\pairs.py

# 4) Demo
python exp\demo_build.py        # 生成 exp/demo/index.html
#    先把服务起在 8902（.\start.ps1），再双击 index.html，点截图即可回跳
```

## 注意

- 视觉调用会花钱（总计 ≈ $0.03，`vlm_cache.jsonl` 可逐条核对）；重复运行会命中缓存，不重复计费。
- 实验只用了四支视频、9 个人工标注的「现场示范」点，**统计意义有限**，见 bench 报告第八节。
- `demo/index.html` 里写死了 `http://127.0.0.1:8902`，换端口时用 `$env:YISHI_DEMO_BASE` 重新生成。
