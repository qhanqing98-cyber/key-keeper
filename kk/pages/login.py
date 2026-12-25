# -*- coding: utf-8 -*-
"""登录页：解锁已有保管箱，或首次创建主密码。"""
import os
import tkinter as tk

import customtkinter as ctk

from .. import config
from ..theme import COLORS, FONT, make_button


class LoginView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=COLORS["bg"])
        self.app = app
        self.first_time = not os.path.exists(config.VAULT_PATH)

        card = ctk.CTkFrame(self, fg_color=COLORS["card"], corner_radius=20,
                            border_width=1, border_color=COLORS["border"])
        card.place(relx=0.5, rely=0.46, anchor="center")

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(padx=44, pady=36)

        ctk.CTkLabel(inner, text="KEYKEEPER", font=(FONT, 26, "bold"),
                     text_color=COLORS["text"]).pack()
        ctk.CTkLabel(inner, text="本地加密 · 密码与文档保管箱", font=(FONT, 12),
                     text_color=COLORS["muted"]).pack(pady=(6, 26))

        ctk.CTkLabel(inner, text="主密码", font=(FONT, 11),
                     text_color=COLORS["muted"]).pack(anchor="w", pady=(0, 4))
        self.pw1 = ctk.CTkEntry(inner, width=290, height=40, show="•", font=(FONT, 13),
                                fg_color=COLORS["bg"], border_color=COLORS["border"])
        self.pw1.pack()

        self.pw2 = None
        if self.first_time:
            ctk.CTkLabel(inner, text="确认主密码", font=(FONT, 11),
                         text_color=COLORS["muted"]).pack(anchor="w", pady=(12, 4))
            self.pw2 = ctk.CTkEntry(inner, width=290, height=40, show="•", font=(FONT, 13),
                                    fg_color=COLORS["bg"], border_color=COLORS["border"])
            self.pw2.pack()

        self.show_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(inner, text="显示密码", variable=self.show_var, font=(FONT, 11),
                        text_color=COLORS["muted"], height=20, checkbox_width=18,
                        checkbox_height=18, corner_radius=4, fg_color=COLORS["accent"],
                        hover_color=COLORS["accent_hover"],
                        command=self._toggle_password).pack(anchor="w", pady=(10, 0))

        self.error = ctk.CTkLabel(inner, text=" ", font=(FONT, 11),
                                  text_color=COLORS["danger"], wraplength=290)
        self.error.pack(pady=(6, 0))

        make_button(inner, "创建保管箱" if self.first_time else "解锁", self.submit,
                    "primary", width=290, height=42).pack(pady=(6, 0))

        tip = ("主密码无法找回，忘记 = 数据永久丢失" if self.first_time
               else "主密码即密钥，输错无法通过，也无法绕过")
        ctk.CTkLabel(inner, text=tip, font=(FONT, 10),
                     text_color=COLORS["dim"]).pack(pady=(16, 0))

        self.pw1.bind("<Return>", lambda e: self.submit())
        if self.pw2 is not None:
            self.pw2.bind("<Return>", lambda e: self.submit())
        self.after(150, self._focus_first)

    def _focus_first(self):
        if self.pw1.winfo_exists():
            self.pw1.focus_set()

    def _toggle_password(self):
        char = "" if self.show_var.get() else "•"
        self.pw1.configure(show=char)
        if self.pw2 is not None:
            self.pw2.configure(show=char)

    def submit(self):
        password = self.pw1.get()
        if not password:
            self.error.configure(text="请输入主密码")
            return
        # unlock 成功会直接切到主界面（本控件随即销毁），失败返回错误文案
        err = self.app.unlock(password, self.pw2.get() if self.pw2 is not None else "")
        if err:
            self.error.configure(text=err)
            self.pw1.focus_set()
            self.pw1.select_range(0, "end")
