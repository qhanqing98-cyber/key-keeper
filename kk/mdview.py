# -*- coding: utf-8 -*-
"""Markdown 渲染层：把 md 文本翻译成 tkinter Text 的带样式片段。

不依赖第三方 markdown 库——tkinter 的 Text 本身支持 tag（字体/颜色/缩进），
逐行判断语法、用正则处理行内标记就够了。
"""
import re
import tkinter as tk

from .theme import COLORS, FONT, MONO

INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*|\[[^\]]+\]\([^)]+\))")


def setup_markdown_tags(box: tk.Text) -> None:
    """预先注册样式 tag。

    注意顺序：tkinter 里后创建的 tag 优先级更高。
    所以先建 bold/italic，再建 h1~h3——这样「标题里再加粗」时标题字号不会被覆盖。
    """
    box.tag_config("bold", font=(FONT, 14, "bold"))
    box.tag_config("italic", font=(FONT, 14, "italic"))
    box.tag_config("code", font=(MONO, 12), background="#2a3040", foreground="#8fd6ff")
    box.tag_config("link", font=(FONT, 14), foreground=COLORS["accent"], underline=True)

    box.tag_config("h1", font=(FONT, 22, "bold"), spacing1=12, spacing3=8)
    box.tag_config("h2", font=(FONT, 18, "bold"), spacing1=14, spacing3=6)
    box.tag_config("h3", font=(FONT, 15, "bold"), spacing1=10, spacing3=4)

    box.tag_config("codeblock", font=(MONO, 12), background="#151a24",
                   foreground="#a8d8ff", lmargin1=14, lmargin2=14, spacing1=2, spacing3=2)
    box.tag_config("quote", font=(FONT, 13, "italic"), foreground=COLORS["muted"],
                   lmargin1=18, lmargin2=18)
    box.tag_config("bullet", lmargin1=8, lmargin2=30)
    box.tag_config("ordered", lmargin1=8, lmargin2=30)
    box.tag_config("hr", foreground="#4a5468")


def _insert_inline(box: tk.Text, text: str, base: list) -> None:
    """插入一行文本，顺带识别 **粗体**、*斜体*、`代码`、[链接](url)。"""
    pos = 0
    for match in INLINE_RE.finditer(text):
        if match.start() > pos:
            box.insert("end", text[pos:match.start()], tuple(base))
        token = match.group(0)
        if token.startswith("**"):
            box.insert("end", token[2:-2], tuple(base + ["bold"]))
        elif token.startswith("`"):
            box.insert("end", token[1:-1], ("code",))
        elif token.startswith("["):
            box.insert("end", re.match(r"\[([^\]]+)\]", token).group(1), tuple(base + ["link"]))
        else:
            box.insert("end", token[1:-1], tuple(base + ["italic"]))
        pos = match.end()
    if pos < len(text):
        box.insert("end", text[pos:], tuple(base))


def render_markdown(box: tk.Text, text: str) -> None:
    """把 md 文本渲染进只读 tk.Text：标题/粗斜体/行内代码/代码块/引用/列表/分隔线/链接。"""
    box.configure(state="normal")
    box.delete("1.0", "end")

    in_code = False
    for line in text.replace("\r\n", "\n").split("\n"):
        stripped = line.rstrip()

        if stripped.strip().startswith("```"):        # 代码围栏：里面原样输出
            in_code = not in_code
            continue
        if in_code:
            box.insert("end", line + "\n", ("codeblock",))
            continue

        if not stripped.strip():                      # 空行
            box.insert("end", "\n")
            continue

        match = re.match(r"^(#{1,6})\s+(.*)$", stripped)     # 标题
        if match:
            level = min(len(match.group(1)), 3)
            _insert_inline(box, match.group(2), [f"h{level}"])
            box.insert("end", "\n")
            continue

        if re.fullmatch(r"\s*(---+|\*\*\*+|___+)\s*", stripped):   # 分隔线
            box.insert("end", "─" * 46 + "\n", ("hr",))
            continue

        if stripped.lstrip().startswith(">"):          # 引用
            _insert_inline(box, stripped.lstrip()[1:].strip(), ["quote"])
            box.insert("end", "\n")
            continue

        match = re.match(r"^\s*[-*+]\s+(.*)$", stripped)     # 无序列表
        if match:
            box.insert("end", "  •  ", ("bullet",))
            _insert_inline(box, match.group(1), ["bullet"])
            box.insert("end", "\n")
            continue

        match = re.match(r"^\s*(\d+[.)])\s+(.*)$", stripped)   # 有序列表
        if match:
            box.insert("end", f"  {match.group(1)}  ", ("ordered",))
            _insert_inline(box, match.group(2), ["ordered"])
            box.insert("end", "\n")
            continue

        _insert_inline(box, stripped, [])               # 普通段落
        box.insert("end", "\n")

    box.configure(state="disabled")


def plain_snippet(text: str, limit: int = 70) -> str:
    """把 md 正文压成一行纯文字摘要，用于文档列表。"""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)               # 去掉代码块
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)             # 链接只留文字
    text = re.sub(r"^[ \t]*(#{1,6}|[-*+>])[ \t]+", "", text, flags=re.M)   # 去掉行首标记
    text = re.sub(r"[`*_~]", "", text)                               # 去掉强调/代码符号
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] + "…" if len(text) > limit else text
