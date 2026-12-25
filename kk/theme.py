# -*- coding: utf-8 -*-
"""外观层：配色、字体、按钮样式。

所有界面文件都从这里取样式，避免每个文件各写一套颜色。
"""
import customtkinter as ctk

COLORS = {
    "bg": "#0f1115",          # 窗口底色
    "sidebar": "#151922",     # 侧边栏
    "card": "#1b2029",        # 卡片
    "card_hover": "#232935",  # 卡片/按钮悬停
    "border": "#262d3b",      # 细边框
    "accent": "#4b8bff",      # 主色（主按钮、链接）
    "accent_hover": "#3b78ea",
    "danger": "#ff5f6d",
    "danger_hover": "#e04b58",
    "text": "#e9ecf3",
    "muted": "#8f99ac",
    "dim": "#5d6678",         # 更弱的说明文字
}

FONT = "Microsoft YaHei UI"   # 中文界面字体
MONO = "Consolas"             # 代码块字体

BUTTON_STYLES = {
    "primary":      dict(fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
                         text_color="#ffffff", border_width=0),
    "ghost":        dict(fg_color="transparent", hover_color=COLORS["card_hover"],
                         text_color=COLORS["muted"], border_width=0),
    "outline":      dict(fg_color="transparent", hover_color=COLORS["card_hover"],
                         text_color=COLORS["text"], border_width=1,
                         border_color=COLORS["border"]),
    "danger":       dict(fg_color=COLORS["danger"], hover_color=COLORS["danger_hover"],
                         text_color="#ffffff", border_width=0),
    "danger_ghost": dict(fg_color="transparent", hover_color="#33222a",
                         text_color=COLORS["danger"], border_width=1,
                         border_color="#4a2b34"),
}


def make_button(master, text, command, kind="ghost", width=96, height=32):
    """统一风格按钮：primary / ghost / outline / danger / danger_ghost。"""
    return ctk.CTkButton(master, text=text, command=command, width=width, height=height,
                         corner_radius=8, font=(FONT, 12), **BUTTON_STYLES[kind])


def toast_label(master):
    """右下角轻提示用的 label（内容由 MainView.toast 负责填）。"""
    return ctk.CTkLabel(master, text="", font=(FONT, 12), fg_color=COLORS["card"],
                        corner_radius=8, text_color=COLORS["accent"], height=30)
