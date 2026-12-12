# 搞搞股票工具箱

Kendy 的私人 A 股工具箱：板块实时追踪（申万一级/二级 9 日涨跌、成交额、涨跌家数）+ 条件选股、成本价、历史数据、钱流、A+H 比价等工具。仅研究自用，非投资建议。

## 链接
- 在线打开工具箱：https://yugecn.github.io/aigaogao-toolbox/
- 原版参考（爱搞搞·升跌对比，时光机存档）：https://web.archive.org/web/20230102215122/https://www.aigaogao.com/tools/pricecompare.html

## 行情来源
- 盘中实时（交易时段每 5 秒刷新）：腾讯 qt.gtimg.cn 为主，新浪 Market_Center.getHQNodeData 备用。
- 收盘后每日更新：腾讯前复权 K 线 + 新浪申万成分。
- 条件选股的“同花顺概念”筛选：同花顺官方概念板块成分（需 HITHINK_FINANCE_API_KEY），每 7 天刷新。
- 同花顺官方数据校验/兜底（需自备 HITHINK_FINANCE_API_KEY，可选）：`data/ths.py` 拉全市场近 10 日日K与复权事件，核对腾讯收盘价/成交额，补齐缺失或落后的股票，结果写 `data/ths_check.json`；失败不影响每日更新。

## 文件
- `index.html`：整个页面，数据内嵌（`const SEC=...`、`const SCR=...`、`const AH=...`、`const THC=...`），双击即可打开。
- `data/update.py`：每日一键更新，在 `data/` 目录运行 `python3 update.py`
  1. `sw.py` 刷新申万行业成分 → `sw.json`
  2. `kl3.py` 拉全部个股 25 日前复权 K 线（腾讯行情）→ `kl3.json`
  3. `build_sec.py` 生成板块数据 → `sec_data.json`
  4. `build_screen.py` 按成本价口径算出全市场最近 5 个交易日的条件选股指标 → `screen_data.json`
  5. `build_ah.py` 重整 A+H 两地上市对照表并取港元兑人民币备用汇率 → `ah_pairs.json`（失败时沿用上一版）
  6. `ths_concepts.py` 同花顺概念板块成分（约 390 个概念）→ `ths_concepts.json`，超过 7 天才重新拉取，生成页面用的 `thc_data.json`；失败只打印警告、沿用旧文件
  7. 把新数据写回 `../index.html`（`const SEC=`、`const SCR=`、`const AH=`、`const THC=`）
- `data/sec_panel.js`：板块面板脚本；`sectors.json`、`swnodes.json`：行业结构。
