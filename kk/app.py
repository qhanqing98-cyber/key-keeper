# -*- coding: utf-8 -*-
"""主窗口：左侧导航 + 内容页，以及程序入口。

这里只负责「组装」和「生命周期」，具体页面逻辑都在 pages/ 里。
"""
import json
import os
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
from cryptography.fernet import InvalidToken

from . import config, crypto
from .pages.accounts import AccountsPage
from .pages.docs import DocsPage
from .pages.login import LoginView
from .storage import empty_data, normalize
from .theme import COLORS, FONT, make_button, toast_label


class MainView(ctk.CTkFrame):
    """解锁后的主界面。"""

    def __init__(self, master, app):
        super().__init__(master, fg_color=COLORS["bg"])
        self.app = app
        self._toast_job = None
        self.pages = {}
        self.nav_buttons = {}
        self.current_page = None

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self._build_sidebar()

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=0, column=1, sticky="nsew", padx=22, pady=20)
        content.grid_rowconfigure(0, weight=1)
        content.grid_columnconfigure(0, weight=1)

        self.pages["accounts"] = AccountsPage(content, self)
        self.pages["docs"] = DocsPage(content, self)
        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="nsew")

        self.toast_label = toast_label(self)
        self.show_page("accounts")

    def _build_sidebar(self):
        side = ctk.CTkFrame(self, fg_color=COLORS["sidebar"], corner_radius=0, width=212)
        side.grid(row=0, column=0, sticky="nsw")
        side.grid_propagate(False)          # 固定宽度，不被子控件撑开
        side.grid_rowconfigure(2, weight=1)

        head = ctk.CTkFrame(side, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(24, 28))
        ctk.CTkLabel(head, text="KEYKEEPER", font=(FONT, 16, "bold"),
                     text_color=COLORS["text"]).pack(anchor="w")
        ctk.CTkLabel(head, text="本地加密保管箱", font=(FONT, 10),
                     text_color=COLORS["dim"]).pack(anchor="w", pady=(2, 0))

        nav = ctk.CTkFrame(side, fg_color="transparent")
        nav.grid(row=1, column=0, sticky="ew", padx=12)
        for key, label in (("accounts", "账号管理"), ("docs", "文档库")):
            btn = ctk.CTkButton(nav, text="  " + label, anchor="w", height=40,
                                corner_radius=9, fg_color="transparent",
                                hover_color=COLORS["card_hover"], text_color=COLORS["muted"],
                                font=(FONT, 13), command=lambda k=key: self.show_page(k))
            btn.pack(fill="x", pady=3)
            self.nav_buttons[key] = btn

        foot = ctk.CTkFrame(side, fg_color="transparent")
        foot.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 18))
        ctk.CTkLabel(foot, text="vault.dat · AES + HMAC", font=(FONT, 9),
                     text_color="#4b5364").pack(anchor="w", pady=(0, 8))
        make_button(foot, "锁定", self.app.lock, "outline",
                    width=180, height=34).pack(fill="x")

    def show_page(self, key):
        self.pages[key].tkraise()
        for name, btn in self.nav_buttons.items():
            active = name == key
            btn.configure(fg_color=COLORS["card"] if active else "transparent",
                          text_color=COLORS["text"] if active else COLORS["muted"],
                          font=(FONT, 13, "bold") if active else (FONT, 13))
        self.pages[key].refresh()
        self.current_page = key

    # ---------- 剪贴板 & 提示 ----------
    def copy_to_clipboard(self, value, label):
        self.clipboard_clear()
        self.clipboard_append(value)
        self.toast(f"已复制{label} · 30 秒后自动清空")
        self.after(30_000, lambda: self._auto_clear(value))

    def _auto_clear(self, value):
        """30 秒后清空剪贴板；用户中途复制了别的内容就不动它。"""
        if not self.winfo_exists():      # 期间可能已经锁定，当前界面已销毁
            return
        try:
            if self.clipboard_get() == value:
                self.clipboard_clear()
                self.toast("剪贴板已自动清空", COLORS["muted"])
        except tk.TclError:
            pass

    def toast(self, message, color=None):
        self.toast_label.configure(text="  " + message + "  ",
                                   text_color=color or COLORS["accent"])
        self.toast_label.place(relx=1.0, rely=1.0, x=-26, y=-18, anchor="se")
        self.toast_label.lift()
        if self._toast_job is not None:
            try:
                self.after_cancel(self._toast_job)
            except ValueError:
                pass
        self._toast_job = self.after(2400, self.toast_label.place_forget)


class KeyKeeperApp(ctk.CTk):
    """应用根窗口：只做三件事——登录、解/加密数据、切界面。"""

    def __init__(self):
        super().__init__(fg_color=COLORS["bg"])
        self.title("KeyKeeper · 本地密码保管箱")
        self.minsize(960, 620)
        self._center(1120, 720)

        self.master_password = None
        self.data = empty_data()
        self.login_view = None
        self.main_view = None
        self.protocol("WM_DELETE_WINDOW", self.destroy)   # 点 X 直接退出
        self.lock()

    def _center(self, width, height):
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{width}x{height}+{max((sw - width) // 2, 0)}+{max((sh - height) // 3, 0)}")

    # ---------- 界面切换 ----------
    def lock(self):
        """锁定：清掉内存里的明文数据和主密码，回到登录页。"""
        self.master_password = None
        self.data = empty_data()
        for widget in self.winfo_children():
            widget.destroy()
        self.main_view = None
        self.login_view = LoginView(self, self)
        self.login_view.pack(fill="both", expand=True)

    def unlock(self, password, confirm):
        """校验/创建保管箱。成功返回 None 并切到主界面，失败返回错误文案。"""
        first_time = not os.path.exists(config.VAULT_PATH)
        try:
            if first_time:
                if len(password) < 6:
                    return "主密码至少 6 位"
                if password != confirm:
                    return "两次输入的密码不一致"
                crypto.create_vault(password)
                data = empty_data()
            else:
                data = crypto.load_vault(password)
        except InvalidToken:
            return "主密码错误，解锁失败"
        except (ValueError, json.JSONDecodeError):
            return "vault.dat 损坏或格式异常"
        except OSError as e:
            return f"读取 vault.dat 失败：{e}"

        self.master_password = password
        self.data = normalize(data)
        for widget in self.winfo_children():
            widget.destroy()
        self.login_view = None
        self.main_view = MainView(self, self)
        self.main_view.pack(fill="both", expand=True)
        return None

    # ---------- 持久化 ----------
    def persist(self) -> bool:
        """整份数据重新加密写盘；失败就弹错误，调用方按返回值决定是否刷新。"""
        try:
            crypto.save_vault(self.master_password, self.data)
            return True
        except (OSError, ValueError) as e:
            messagebox.showerror("保存失败", f"写入 vault.dat 失败：\n{e}", parent=self)
            return False


def main():
    ctk.set_appearance_mode("dark")
    app = KeyKeeperApp()
    app.mainloop()
