# -*- coding: utf-8 -*-
"""文档页：文档库列表 + 单篇文档的编辑/预览。"""
import os
import re
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk

from ..dialogs import ask_dialog
from ..mdview import plain_snippet, render_markdown, setup_markdown_tags
from ..storage import now_str
from ..theme import COLORS, FONT, make_button


class DocsPage(ctk.CTkFrame):
    """文档库：列表视图 ↔ 编辑视图，两者占同一个网格位置。"""

    def __init__(self, master, main):
        super().__init__(master, fg_color="transparent")
        self.main = main
        self.app = main.app
        self.editor = None
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.list_view = ctk.CTkFrame(self, fg_color="transparent")
        self.list_view.grid(row=0, column=0, sticky="nsew")
        self.list_view.grid_rowconfigure(2, weight=1)
        self.list_view.grid_columnconfigure(0, weight=1)

        head = ctk.CTkFrame(self.list_view, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(head, text="文档库", font=(FONT, 22, "bold"),
                     text_color=COLORS["text"]).pack(side="left")
        self.count = ctk.CTkLabel(head, text="", font=(FONT, 11),
                                  text_color=COLORS["muted"])
        self.count.pack(side="left", padx=(12, 0), pady=(8, 0))
        make_button(head, "导入文件", self.import_file, "outline",
                    width=92, height=34).pack(side="right", padx=(8, 0))
        make_button(head, "+ 新建文档", self.new_doc, "primary",
                    width=116, height=34).pack(side="right")

        bar = ctk.CTkFrame(self.list_view, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", pady=(14, 10))
        self.search = ctk.CTkEntry(bar, width=280, height=34,
                                   placeholder_text="搜索标题 / 正文内容",
                                   placeholder_text_color="#6b7688", font=(FONT, 12),
                                   fg_color=COLORS["card"], border_color=COLORS["border"])
        self.search.pack(side="left")
        self.search.bind("<KeyRelease>", lambda e: self.refresh())

        self.list = ctk.CTkScrollableFrame(self.list_view, fg_color="transparent")
        self.list.grid(row=2, column=0, sticky="nsew")

    # ---------- 列表 ----------
    def refresh(self):
        if self.editor is not None:
            return          # 编辑中不刷新列表，避免下标错位
        for widget in self.list.winfo_children():
            widget.destroy()

        docs = self.app.data["docs"]
        keyword = self.search.get().strip().lower()
        shown = 0
        for idx, doc in enumerate(docs):
            haystack = f'{doc["title"]} {doc["content"]}'.lower()
            if keyword and keyword not in haystack:
                continue
            self._build_card(idx, doc)
            shown += 1

        if shown == 0:
            text = "没有匹配的文档" if keyword else "还没有文档，点右上角「+ 新建文档」"
            ctk.CTkLabel(self.list, text=text, font=(FONT, 12),
                         text_color=COLORS["dim"]).pack(pady=50)
        self.count.configure(text=f"共 {len(docs)} 篇 · 显示 {shown} 篇")

    def _build_card(self, idx, doc):
        card = ctk.CTkFrame(self.list, fg_color=COLORS["card"], corner_radius=12,
                            border_width=1, border_color=COLORS["border"])
        card.pack(fill="x", padx=2, pady=(0, 8))
        card.grid_columnconfigure(1, weight=1)

        badge = ctk.CTkLabel(card, text=doc["fmt"].upper(), width=40, height=22,
                             corner_radius=6, font=(FONT, 10, "bold"),
                             fg_color="#26324a", text_color="#9db8ff")
        badge.grid(row=0, column=0, padx=(16, 12), pady=16, sticky="n")

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.grid(row=0, column=1, sticky="w", pady=12)
        ctk.CTkLabel(body, text=doc["title"] or "（未命名）", font=(FONT, 14, "bold"),
                     text_color=COLORS["text"], anchor="w").pack(anchor="w")

        preview = plain_snippet(doc["content"]) or "（空文档）"
        ctk.CTkLabel(body, text=preview, font=(FONT, 11), text_color=COLORS["muted"],
                     anchor="w").pack(anchor="w", pady=(2, 0))
        ctk.CTkLabel(body, text=f'{len(doc["content"])} 字符 · 修改于 {doc["updated"]}',
                     font=(FONT, 10), text_color=COLORS["dim"],
                     anchor="w").pack(anchor="w", pady=(4, 0))

        acts = ctk.CTkFrame(card, fg_color="transparent")
        acts.grid(row=0, column=2, sticky="e", padx=(8, 14))
        make_button(acts, "打开", lambda: self.open_doc(idx), "outline",
                    width=64, height=30).pack(side="left", padx=2)
        make_button(acts, "删除", lambda: self.delete_doc(idx), "danger_ghost",
                    width=62, height=30).pack(side="left")

        # 点卡片空白处也能打开（_e 给默认值：无论谁触发这个绑定都不会报参数错）
        for widget in (card, body):
            widget.bind("<Button-1>", lambda _e=None, i=idx: self.open_doc(i))

    # ---------- 视图切换 ----------
    def show_list(self):
        if self.editor is not None:
            self.editor.destroy()
            self.editor = None
        self.list_view.grid()
        self.refresh()

    def open_doc(self, idx):
        if self.editor is not None:
            self.editor.destroy()
        self.list_view.grid_remove()
        self.editor = DocEditor(self, idx)
        self.editor.grid(row=0, column=0, sticky="nsew")

    # ---------- 新建 / 导入 / 删除 ----------
    def new_doc(self):
        self.app.data["docs"].append({"title": "未命名文档", "fmt": "md", "content": "",
                                      "created": now_str(), "updated": now_str()})
        self.app.persist()
        self.open_doc(len(self.app.data["docs"]) - 1)

    def import_file(self):
        path = filedialog.askopenfilename(
            parent=self, title="导入 txt / md 文件",
            filetypes=[("文本文件", "*.txt *.md"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError as e:
            self.main.toast(f"读取失败：{e}", COLORS["danger"])
            return

        text = None
        for encoding in ("utf-8-sig", "utf-8", "gbk"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = raw.decode("utf-8", errors="replace")

        fmt = "md" if path.lower().endswith(".md") else "txt"
        self.app.data["docs"].append({
            "title": os.path.splitext(os.path.basename(path))[0],
            "fmt": fmt, "content": text,
            "created": now_str(), "updated": now_str(),
        })
        self.app.persist()
        self.open_doc(len(self.app.data["docs"]) - 1)
        self.main.toast("已导入并加密保存")

    def delete_doc(self, idx):
        title = self.app.data["docs"][idx]["title"]
        ask_dialog(self, "删除文档", f"确定删除「{title}」吗？删除后无法恢复。",
                   [("cancel", "取消", "outline"), ("yes", "删除", "danger")],
                   lambda choice: self._confirm_delete(idx, choice))

    def _confirm_delete(self, idx, choice):
        if choice != "yes":
            return
        self.app.data["docs"].pop(idx)
        self.app.persist()
        self.refresh()
        self.main.toast("文档已删除")


class DocEditor(ctk.CTkFrame):
    """单篇文档的编辑 / 预览界面。"""

    def __init__(self, master, idx):
        super().__init__(master, fg_color="transparent")
        self.page = master
        self.app = master.app
        self.main = master.main
        self.idx = idx
        self.doc = self.app.data["docs"][idx]
        self.snapshot = self.doc["content"]      # 用于判断是否有未保存修改
        self.preview_visible = False

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # --- 顶栏 ---
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        make_button(top, "← 返回", self.go_back, "ghost",
                    width=70, height=34).pack(side="left")

        self.title_var = tk.StringVar(value=self.doc["title"])
        self.title_entry = ctk.CTkEntry(top, textvariable=self.title_var, width=260,
                                        height=34, font=(FONT, 14, "bold"),
                                        fg_color=COLORS["bg"], corner_radius=8,
                                        border_width=1, border_color=COLORS["border"])
        self.title_entry.pack(side="left", padx=(6, 10))

        self.fmt_var = tk.StringVar(value="MD" if self.doc["fmt"] == "md" else "TXT")
        ctk.CTkSegmentedButton(top, values=["TXT", "MD"], variable=self.fmt_var,
                               width=112, height=30, font=(FONT, 11),
                               selected_color=COLORS["accent"],
                               selected_hover_color=COLORS["accent_hover"],
                               unselected_color=COLORS["card"],
                               unselected_hover_color=COLORS["card_hover"],
                               text_color=COLORS["text"],
                               command=self._on_fmt_change).pack(side="left")

        acts = ctk.CTkFrame(top, fg_color="transparent")
        acts.pack(side="right")
        make_button(acts, "导出", self.export_doc, "outline",
                    width=64, height=32).pack(side="left", padx=3)
        self.preview_btn = make_button(acts, "预览", self.toggle_preview, "outline",
                                       width=64, height=32)
        self.preview_btn.pack(side="left", padx=3)
        make_button(acts, "保存", self.save, "primary",
                    width=68, height=32).pack(side="left", padx=3)
        make_button(acts, "删除", self.delete_doc, "danger_ghost",
                    width=62, height=32).pack(side="left", padx=3)

        if self.doc["fmt"] != "md":
            self.preview_btn.configure(state="disabled")

        # --- 元信息 ---
        self.meta = ctk.CTkLabel(self, text="", font=(FONT, 10), text_color=COLORS["dim"])
        self.meta.grid(row=1, column=0, sticky="w", pady=(6, 0))

        # --- 正文：编辑框 + 预览框叠在同一格 ---
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=2, column=0, sticky="nsew", pady=(10, 0))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)

        self.text = ctk.CTkTextbox(body, fg_color=COLORS["card"], border_width=1,
                                   border_color=COLORS["border"], corner_radius=12,
                                   font=(FONT, 14), wrap="word")
        self.text.grid(row=0, column=0, sticky="nsew")
        self.text.insert("1.0", self.doc["content"])

        self.preview = tk.Text(body, bg=COLORS["card"], fg=COLORS["text"], bd=0,
                               relief="flat", highlightthickness=1,
                               highlightbackground=COLORS["border"], wrap="word",
                               padx=18, pady=14, font=(FONT, 14), cursor="arrow",
                               spacing1=2, spacing3=2)
        self.preview.grid(row=0, column=0, sticky="nsew")
        self.preview_sb = ctk.CTkScrollbar(body, command=self.preview.yview)
        self.preview_sb.grid(row=0, column=1, sticky="ns", padx=(6, 0))
        self.preview.configure(yscrollcommand=self.preview_sb.set)
        setup_markdown_tags(self.preview)
        self.preview.grid_remove()
        self.preview_sb.grid_remove()
        self.preview.configure(state="disabled")

        self.text.bind("<Control-s>", self._on_ctrl_s)
        self.title_entry.bind("<Control-s>", self._on_ctrl_s)
        self._refresh_meta()

    # ---------- 小工具 ----------
    def current_text(self) -> str:
        return self.text.get("1.0", "end-1c")

    def _on_ctrl_s(self, _event=None):
        self.save()
        return "break"

    def _refresh_meta(self):
        self.meta.configure(
            text=f'{self.fmt_var.get()} · {len(self.current_text())} 字符 · '
                 f'创建于 {self.doc["created"]} · 最后保存 {self.doc["updated"]}')

    # ---------- 预览 ----------
    def toggle_preview(self):
        if not self.preview_visible:
            render_markdown(self.preview, self.current_text())
            self.text.grid_remove()
            self.preview.grid()
            self.preview_sb.grid()
            self.preview_visible = True
            self.preview_btn.configure(text="编辑")
        else:
            self.preview.grid_remove()
            self.preview_sb.grid_remove()
            self.text.grid()
            self.preview_visible = False
            self.preview_btn.configure(text="预览")

    def _on_fmt_change(self, value):
        if value == "TXT":
            if self.preview_visible:
                self.toggle_preview()          # 纯文本没有可渲染的内容，退回编辑
            self.preview_btn.configure(state="disabled")
        else:
            self.preview_btn.configure(state="normal")
        self._refresh_meta()

    # ---------- 保存 / 导出 / 删除 / 返回 ----------
    def save(self, quiet=False):
        title = self.title_var.get().strip() or "未命名文档"
        fmt = "md" if self.fmt_var.get() == "MD" else "txt"
        content = self.current_text()

        self.doc.update({"title": title, "fmt": fmt, "content": content,
                         "updated": now_str()})
        if not self.app.persist():
            return False

        self.snapshot = content
        self.title_var.set(title)
        self._refresh_meta()
        if not quiet:
            self.main.toast("已保存到加密库")
        return True

    def export_doc(self):
        title = self.title_var.get().strip() or "未命名"
        ext = ".md" if self.fmt_var.get() == "MD" else ".txt"
        path = filedialog.asksaveasfilename(
            parent=self, title="导出为明文文件",
            initialfile=re.sub(r'[\\/:*?"<>|]+', "_", title) + ext,
            defaultextension=ext,
            filetypes=[("Markdown", "*.md"), ("纯文本", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.current_text())
        except OSError as e:
            self.main.toast(f"导出失败：{e}", COLORS["danger"])
            return
        self.main.toast("已导出为明文文件，请注意保管")

    def delete_doc(self):
        title = self.title_var.get().strip() or "未命名文档"
        ask_dialog(self, "删除文档", f"确定删除「{title}」吗？删除后无法恢复。",
                   [("cancel", "取消", "outline"), ("yes", "删除", "danger")],
                   self._confirm_delete)

    def _confirm_delete(self, choice):
        if choice != "yes":
            return
        self.app.data["docs"].pop(self.idx)
        self.app.persist()
        self.page.show_list()
        self.main.toast("文档已删除")

    def go_back(self):
        content = self.current_text()
        title = self.title_var.get().strip()
        changed = content != self.snapshot or title != self.doc["title"]

        if changed:
            ask_dialog(self, "未保存的修改", "这篇文档还有没保存的改动。",
                       [("cancel", "取消", "outline"),
                        ("discard", "放弃修改", "ghost"),
                        ("save", "保存并返回", "primary")],
                       self._leave_choice)
            return
        if not content and title in ("", "未命名文档"):
            # 新建后什么都没写就返回：直接丢掉这条空文档，别留垃圾
            self.app.data["docs"].pop(self.idx)
            self.app.persist()
            self.page.show_list()
            return
        self.page.show_list()

    def _leave_choice(self, choice):
        if choice == "cancel":
            return
        if choice == "save" and not self.save(quiet=True):
            return
        self.page.show_list()
