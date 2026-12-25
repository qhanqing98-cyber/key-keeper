# -*- coding: utf-8 -*-
"""账号页：卡片列表 + 搜索 + 增删改 + 复制。"""
import customtkinter as ctk

from ..dialogs import AccountDialog, ask_dialog
from ..theme import COLORS, FONT, make_button


class AccountsPage(ctk.CTkFrame):
    def __init__(self, master, main):
        super().__init__(master, fg_color="transparent")
        self.main = main
        self.app = main.app
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # --- 标题行 ---
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(head, text="账号管理", font=(FONT, 22, "bold"),
                     text_color=COLORS["text"]).pack(side="left")
        self.count = ctk.CTkLabel(head, text="", font=(FONT, 11),
                                  text_color=COLORS["muted"])
        self.count.pack(side="left", padx=(12, 0), pady=(8, 0))
        make_button(head, "+ 添加账号", self.add_account, "primary",
                    width=116, height=34).pack(side="right")

        # --- 工具栏：搜索 ---
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", pady=(14, 10))
        self.search = ctk.CTkEntry(bar, width=280, height=34,
                                   placeholder_text="搜索名称 / 用户名 / 备注",
                                   placeholder_text_color="#6b7688", font=(FONT, 12),
                                   fg_color=COLORS["card"], border_color=COLORS["border"])
        self.search.pack(side="left")
        self.search.bind("<KeyRelease>", lambda e: self.refresh())

        # --- 卡片列表 ---
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.grid(row=2, column=0, sticky="nsew")

    def refresh(self):
        """按搜索词过滤后重建卡片。数据源始终是 app.data["accounts"]。"""
        for widget in self.list.winfo_children():
            widget.destroy()

        accounts = self.app.data["accounts"]
        keyword = self.search.get().strip().lower()
        shown = 0
        for idx, account in enumerate(accounts):
            haystack = f'{account["name"]} {account["username"]} {account["note"]}'.lower()
            if keyword and keyword not in haystack:
                continue
            self._build_card(idx, account)
            shown += 1

        if shown == 0:
            text = "没有匹配的账号" if keyword else "还没有账号，点右上角「+ 添加账号」开始"
            ctk.CTkLabel(self.list, text=text, font=(FONT, 12),
                         text_color=COLORS["dim"]).pack(pady=50)
        self.count.configure(text=f"共 {len(accounts)} 条 · 显示 {shown} 条")

    def _build_card(self, idx, account):
        card = ctk.CTkFrame(self.list, fg_color=COLORS["card"], corner_radius=12,
                            border_width=1, border_color=COLORS["border"])
        card.pack(fill="x", padx=2, pady=(0, 8))
        card.grid_columnconfigure(0, weight=1)

        info = ctk.CTkFrame(card, fg_color="transparent")
        info.grid(row=0, column=0, sticky="w", padx=18, pady=12)
        ctk.CTkLabel(info, text=account["name"] or "（未命名）", font=(FONT, 14, "bold"),
                     text_color=COLORS["text"], anchor="w").pack(anchor="w")

        note = account["note"] if len(account["note"]) <= 60 else account["note"][:60] + "…"
        sub = " · ".join(part for part in (account["username"], note) if part)
        if sub:
            ctk.CTkLabel(info, text=sub, font=(FONT, 11), text_color=COLORS["muted"],
                         anchor="w").pack(anchor="w", pady=(2, 0))

        acts = ctk.CTkFrame(card, fg_color="transparent")
        acts.grid(row=0, column=1, sticky="e", padx=(8, 14))
        make_button(acts, "复制账号", lambda: self._copy(idx, "username", "用户名"),
                    "ghost", width=76, height=30).pack(side="left", padx=2)
        make_button(acts, "复制密码", lambda: self._copy(idx, "password", "密码"),
                    "ghost", width=76, height=30).pack(side="left", padx=2)
        make_button(acts, "编辑", lambda: self.edit_account(idx),
                    "outline", width=62, height=30).pack(side="left", padx=2)
        make_button(acts, "删除", lambda: self.delete_account(idx),
                    "danger_ghost", width=62, height=30).pack(side="left", padx=(2, 0))

    # ---------- 增删改 ----------
    def add_account(self):
        AccountDialog(self, "添加账号", on_save=self._apply_new_account)

    def _apply_new_account(self, account):
        self.app.data["accounts"].append(account)
        if self.app.persist():
            self.main.toast("账号已加入加密库")
        self.refresh()

    def edit_account(self, idx):
        current = dict(self.app.data["accounts"][idx])
        AccountDialog(self, "编辑账号", entry=current,
                      on_save=lambda account: self._apply_edit(idx, account))

    def _apply_edit(self, idx, account):
        self.app.data["accounts"][idx] = account
        if self.app.persist():
            self.main.toast("修改已保存")
        self.refresh()

    def delete_account(self, idx):
        name = self.app.data["accounts"][idx]["name"]
        ask_dialog(self, "删除账号", f"确定删除「{name}」吗？删除后无法恢复。",
                   [("cancel", "取消", "outline"), ("yes", "删除", "danger")],
                   lambda choice: self._confirm_delete(idx, choice))

    def _confirm_delete(self, idx, choice):
        if choice != "yes":
            return
        self.app.data["accounts"].pop(idx)
        self.app.persist()
        self.refresh()
        self.main.toast("已删除")

    def _copy(self, idx, field, label):
        value = self.app.data["accounts"][idx][field]
        if not value:
            self.main.toast(f"这条没有{label}", COLORS["danger"])
            return
        self.main.copy_to_clipboard(value, label)
