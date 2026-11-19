"""Load the demonstration fact-check and fact for the example post EX02BUDGET, so the local pages show what a
finished report and fact card look like. Everything in it — the proposal, the figures and every source — is
invented; the sources point at example domains.

Run inside your data folder after importing examples/posts.example.jsonl:

    uv run python ../examples/load_demo.py
"""
from pathlib import Path

from twmemokit import factcheck_cli
from twmemokit.config import load_config
from twmemokit.tools.stmt import P, S, write

HERE = Path(__file__).resolve().parent

factcheck_cli.save(load_config(), HERE / "factcheck.example.json")
write({"EX02BUDGET": (
    [S("乙黨團 2026-09-08 提案刪減某部會「偏鄉網路升級計畫」30 億元，理由是執行率低；委員會 2026-09-15 決議凍結 10 億元，"
       "刪減提案未通過（虛構示範）。",
       "預算刪凍", ["乙黨團"], [0], ev=["ly-budget-0908", "ly-budget-0915"], date="2026-09-08", place="中央",
       rt=[["中央", "預算與財政"]])],
    [P("某部會首長", "官方", "計畫執行率截至 2026 年 8 月底已達 72%（虛構示範）。", ev="minister-0909")])})
print("demo report and fact loaded for EX02BUDGET (invented; see examples/factcheck.example.json)")
