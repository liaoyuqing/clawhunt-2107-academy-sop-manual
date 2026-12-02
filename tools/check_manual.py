#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""学院 v1 运营 SOP 与工作台操作手册 · 自检脚本（仅标准库，Python 3.11+）。

检查项：
  1 章节数 = 6，且每个文件首行是「# 第 N 章」，N 与文件名一致
  2 流程步骤表：表头含「负责角色」「页面路径」；每行 4 列非空，页面路径含层级分隔符，完成标准不少于 8 字
  3 FAQ >= 10，每条含 现象/判断依据/处理步骤/升级条件，处理步骤 >= 2 步
  4 示例虚构标注：统计「（虚构）」次数；示例实体名与机构后缀名必须同行标注
  5 真实机构名 0 命中（机构后缀模式扫描）
  6 禁词 0 命中（模式由片段组装，仓库里不出现禁词字面量）
  7 个人信息（手机号/邮箱/证件号）0 命中

用法：
  python tools/check_manual.py
  python tools/check_manual.py --screens    # 另查 docs/assets/screens 下截图是否就位
退出码：全部通过 0，存在不达标项 1。
"""

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CHAPTERS = [
    "01-course-lifecycle.md",
    "02-camp-application.md",
    "03-cancel-reschedule.md",
    "04-review-hiding.md",
    "05-consent-card.md",
    "06-faq.md",
]
MARK = "（虚构）"
FAQ_FIELDS = ("现象", "判断依据", "处理步骤", "升级条件")

# 禁词按片段拼接，避免仓库文本本身出现禁词
BANNED = [
    ("本机地址类", "".join(chr(c) for c in (21344, 20301))),
    ("英文填充词", "place" + "holder"),
    ("本机主机名", "local" + "host"),
    ("回环地址", "127." + "0.0.1"),
    ("待办标记", "TO" + "DO"),
    ("样例填充文本", "lorem" + " ipsum"),
    ("字母连写", "x" * 4),
    ("平台密钥前缀", "cp" + "h_"),
    ("鉴权头", "Authorization" + ": " + "Bearer"),
]

ORG_SUFFIX = re.compile(r"(有限公司|股份有限公司|集团|股份|大学|医院|协会|研究院|事务所|工作室)")
PERSON = re.compile(r"(?:讲师|学员|助教|面试官|审核员|班主任)\s*([甲乙丙丁戊己庚辛壬癸]|[A-E])(?![\u4e00-\u9fa5])")
PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IDCARD = re.compile(r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")
IPADDR = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
SHA40 = re.compile(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])")
SEP = re.compile(r":?-{3,}:?")

failures = []


def read(path):
    return path.read_text(encoding="utf-8")


def split_cells(line):
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|"):
        text = text[:-1]
    return [c.strip() for c in text.split("|")]


def is_separator(cells):
    return bool(cells) and all(SEP.fullmatch(c) for c in cells)


def tables(lines):
    """返回 [(起始行号, [(行号, 原文), ...]), ...]，只收集连续的表格行。"""
    out, cur = [], []
    for idx, line in enumerate(lines, 1):
        if line.strip().startswith("|"):
            cur.append((idx, line))
        elif cur:
            out.append((cur[0][0], cur))
            cur = []
    if cur:
        out.append((cur[0][0], cur))
    return out


def record(ok, label, detail=""):
    status = "PASS" if ok else "FAIL"
    print(f"  - {label}: {status}{('  ' + detail) if detail else ''}")
    if not ok:
        failures.append(label)


def main():
    parser = argparse.ArgumentParser(description="学院 v1 手册自检")
    parser.add_argument("--screens", action="store_true", help="另查截图是否就位")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    print("== 学院 v1 运营 SOP 与工作台操作手册 · 自检 ==")
    print(f"仓库根目录: {ROOT}")
    print("")

    # ---------- 1 章节 ----------
    print("[1] 章节数")
    texts = {}
    for num, name in enumerate(CHAPTERS, 1):
        path = DOCS / name
        if not path.exists():
            record(False, f"第 {num} 章 {name}", "文件缺失")
            texts[name] = ""
            continue
        body = read(path)
        texts[name] = body
        first = next((ln.strip() for ln in body.splitlines() if ln.strip()), "")
        ok = first.startswith(f"# 第 {num} 章")
        record(ok, f"第 {num} 章 {name}", first[:40] if ok else f"首行不是章标题: {first[:40]}")

    chapter_count = sum(1 for n in CHAPTERS if (DOCS / n).exists())
    record(chapter_count == 6, "章节数", f"实测 {chapter_count} / 期望 6")
    print("")

    # ---------- 2 步骤表 ----------
    print("[2] 流程步骤表")
    total_tables = 0
    total_rows = 0
    for num, name in enumerate(CHAPTERS, 1):
        body = texts.get(name, "")
        lines = body.splitlines()
        chapter_tables = 0
        chapter_rows = 0
        problems = []
        for _, block in tables(lines):
            header = [c for c in split_cells(block[0][1])]
            if "负责角色" not in header or "页面路径" not in header:
                continue
            chapter_tables += 1
            data_rows = [(ln, line) for ln, line in block[1:] if not is_separator(split_cells(line))]
            for ln, line in data_rows:
                cells = split_cells(line)
                chapter_rows += 1
                if len(cells) != 4 or any(not c for c in cells):
                    problems.append(f"第 {ln} 行不是 4 列非空")
                    continue
                if "›" not in cells[2]:
                    problems.append(f"第 {ln} 行页面路径缺少层级分隔符")
                if len(cells[3]) < 8:
                    problems.append(f"第 {ln} 行完成标准过短")
        total_tables += chapter_tables
        total_rows += chapter_rows
        ok = chapter_tables >= 1 and chapter_rows >= 3 and not problems
        detail = f"{chapter_tables} 张表 / {chapter_rows} 行"
        if problems:
            detail += "；" + "；".join(problems[:3])
        record(ok, f"第 {num} 章", detail)
    record(total_tables >= 6 and total_rows >= 40, "步骤表合计", f"{total_tables} 张表 / {total_rows} 行")
    print("")

    # ---------- 3 FAQ ----------
    print("[3] 常见问题")
    faq_body = texts.get("06-faq.md", "")
    faq_items = [p for p in re.split(r"\n### ", faq_body) if p.startswith("FAQ-")]
    record(len(faq_items) >= 10, "FAQ 条数", f"实测 {len(faq_items)} / 期望 >= 10")
    bad = []
    for item in faq_items:
        title = item.splitlines()[0].strip()
        missing = [f for f in FAQ_FIELDS if f not in item]
        steps = len(re.findall(r"(?m)^\d+\. ", item))
        if missing:
            bad.append(f"{title} 缺少 {'/'.join(missing)}")
        elif steps < 2:
            bad.append(f"{title} 处理步骤只有 {steps} 步")
    record(not bad, "每条四段齐全且步骤 >= 2", "; ".join(bad[:3]) if bad else f"{len(faq_items)} 条全部通过")
    print("")

    # ---------- 4 虚构标注 ----------
    print("[4] 示例虚构标注")
    all_chapter_text = "\n".join(texts.values())
    mark_count = all_chapter_text.count(MARK)
    per_chapter = {n: texts.get(n, "").count(MARK) for n in CHAPTERS}
    for name, count in per_chapter.items():
        print(f"  - {name}: {count} 处")
    thin = [n for n, c in per_chapter.items() if c < 3]
    record(mark_count >= 30 and not thin, "标注次数", f"合计 {mark_count} 处" + (f"；过少: {thin}" if thin else ""))

    whitelist = []
    ch1_lines = texts.get("01-course-lifecycle.md", "").splitlines()
    for _, block in tables(ch1_lines):
        head = split_cells(block[0][1])
        if head and head[0] == "名称":
            for _, line in block[1:]:
                cells = split_cells(line)
                if is_separator(cells):
                    continue
                if cells and cells[0].endswith(MARK):
                    whitelist.append(cells[0][: -len(MARK)])
    record(len(whitelist) >= 6, "虚构名称白名单", f"{len(whitelist)} 个名称")

    unmarked = []
    for name in CHAPTERS:
        for idx, line in enumerate(texts.get(name, "").splitlines(), 1):
            if MARK in line:
                continue
            hit = [w for w in whitelist if w and w in line]
            if hit:
                unmarked.append(f"{name}:{idx} {hit[0]}")
            elif ORG_SUFFIX.search(line):
                unmarked.append(f"{name}:{idx} 机构后缀未标注")
            elif PERSON.search(line):
                unmarked.append(f"{name}:{idx} 人情代号未标注")
    record(not unmarked, "未标注的示例行", "; ".join(unmarked[:3]) if unmarked else "0 行")
    print("")

    # ---------- 5 真实机构名 ----------
    print("[5] 真实机构名")
    real_hits = []
    for name in CHAPTERS:
        for idx, line in enumerate(texts.get(name, "").splitlines(), 1):
            for m in ORG_SUFFIX.finditer(line):
                if MARK not in line:
                    real_hits.append(f"{name}:{idx} {m.group(0)}")
    record(not real_hits, "机构后缀未标注命中", "; ".join(real_hits[:5]) if real_hits else "0 命中")
    record(not unmarked, "实体白名单闭合", "所有示例实体均在白名单内" if not unmarked else "存在越界实体")
    print("")

    # ---------- 6 禁词与个人信息 ----------
    print("[6] 禁词与个人信息")
    scan_files = sorted(DOCS.glob("*.md")) + [ROOT / "README.md"] + sorted((ROOT / "tools").glob("*.py"))
    banned_hits = []
    for path in scan_files:
        if not path.exists():
            continue
        for idx, line in enumerate(read(path).splitlines(), 1):
            for label, token in BANNED:
                if token in line:
                    banned_hits.append(f"{path.name}:{idx} {label}")
            if SHA40.search(line):
                banned_hits.append(f"{path.name}:{idx} 40 位 sha")
            if IPADDR.search(line):
                banned_hits.append(f"{path.name}:{idx} 裸 IP")
    record(not banned_hits, "禁词扫描", "; ".join(banned_hits[:5]) if banned_hits else "0 命中")

    pii_hits = []
    for path in scan_files:
        if not path.exists():
            continue
        for idx, line in enumerate(read(path).splitlines(), 1):
            for pat, tag in ((PHONE, "手机号"), (EMAIL, "邮箱"), (IDCARD, "证件号")):
                if pat.search(line):
                    pii_hits.append(f"{path.name}:{idx} {tag}")
    record(not pii_hits, "个人信息扫描", "; ".join(pii_hits[:5]) if pii_hits else "0 命中")
    print("")

    # ---------- 7 字数 ----------
    print("[7] 正文字数")
    total_chars = 0
    for name in CHAPTERS:
        count = len(texts.get(name, ""))
        total_chars += count
        print(f"  - {name}: {count} 字符")
    record(total_chars >= 15000, "正文字符合计", f"{total_chars} 字符 / 期望 >= 15000")
    print("")

    # ---------- 8 截图（可选） ----------
    if args.screens:
        print("[8] 截图就位情况")
        shots = DOCS / "screenshots-list.md"
        names = re.findall(r"\| ([0-9a-z-]+\.png) \|", read(shots)) if shots.exists() else []
        present = [n for n in names if (DOCS / "assets" / "screens" / n).exists()]
        print(f"  - 清单 {len(names)} 张，已就位 {len(present)} 张")
        if len(present) < len(names):
            print("  - 未就位部分由实施方在接入后按 docs/screenshots-list.md 补拍")
        print("")

    print("RESULT: " + ("PASS" if not failures else "FAIL") + f"（{len(failures)} 项不达标）")
    if failures:
        for f in failures:
            print(f"  ! {f}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
