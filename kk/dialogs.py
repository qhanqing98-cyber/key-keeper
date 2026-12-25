# -*- coding: utf-8 -*-
"""弹窗层：账号表单、通用确认框。

设计要点（也是上一版卡死界面的根因）：
    1. 不用 wait_window()——它会开启嵌套事件循环，调用方被挂住；
    2. 不用手动 withdraw()/deiconify()——customtkinter 的 Toplevel 自己管理窗口创建时机，
       手动 withdraw 后可能永远停在 withdrawn（不可见）状态；
    3. 只有窗口「确实可见」时才 grab_set()，否则会出现
       「窗口没显示、却把所有鼠标输入都抢走」→ 主界面完全点不动。
    结果统一用回调交给调用方，主循环永远不被阻塞。
"""
import tkinter as tk

import customtkinter as ctk

from .theme import COLORS, FONT, make_button


class BaseDialog(ctk.CTkToplevel):
    """弹窗公共外壳：居中、置顶焦点、按条件抢输入。"""

    def __init__(self, master, title):
        super().__init__(master)
        self._parent = master
        self.title(title)
        self.resizable(False, False)
        self.configure(fg_color=COLORS["bg"])
        self.transient(master.winfo_toplevel())      # 跟随主窗口最小化
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda e: self.destroy())

    def finalize(self):
        """组件都建好之后调用：按内容算尺寸、居中、60ms 后再决定是否抢输入。"""
        self.update_idletasks()
        width = max(self.winfo_reqwidth(), 360)
        height = self.winfo_reqheight()
        top = self._parent.winfo_toplevel()
        x = top.winfo_rootx() + (top.winfo_width() - width) // 2
        y = top.winfo_rooty() + (top.winfo_height() - height) // 3
        self.geometry(f"{width}x{height}+{max(x, 0)}+{max(y, 0)}")
        self.lift()
        # 窗口真正映射出来（<Map>）后再抢输入；再兜一个延时重试
        self.bind("<Map>", lambda e: self._grab_when_visible())
        self.after(80, self._grab_when_visible)

    def _grab_when_visible(self):
        if not self.winfo_exists() or not self.winfo_viewable():
            return                                   # 没显示出来就别抢输入
        try:
            self.grab_set()
        except tk.TclError:
            return
        self.focus_force()


class AccountDialog(BaseDialog):
    """添加 / 编辑账号的表单弹窗。保存结果通过 on_save(dict) 回调返回。"""

    FIELDS = [("name", "名称 *", ""), ("username", "用户名 / 账号", ""),
              ("password", "密码", ""), ("note", "备注", "可选")]

    def __init__(self, master, title, entry=None, on_save=None):
        super().__init__(master, title)
        self.on_save = on_save

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=28, pady=24)

        ctk.CTkLabel(body, text=title, font=(FONT, 17, "bold"),
                     text_color=COLORS["text"]).pack(anchor="w", pady=(0, 16))

        self.entries = {}
        for key, label, placeholder in self.FIELDS:
            ctk.CTkLabel(body, text=label, font=(FONT, 11),
                         text_color=COLORS["muted"]).pack(anchor="w", pady=(8, 3))
            ent = ctk.CTkEntry(body, width=340, height=36, font=(FONT, 13),
                               fg_color=COLORS["card"], border_color=COLORS["border"],
                               placeholder_text=placeholder,
                               placeholder_text_color="#6b7688")
            if key == "password":
                ent.configure(show="•")
            if entry and entry.get(key):
                ent.insert(0, entry[key])
            ent.pack(fill="x")
            self.entries[key] = ent

        self.show_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(body, text="显示密码", variable=self.show_var,
                        font=(FONT, 11), text_color=COLORS["muted"], height=22,
                        checkbox_width=18, checkbox_height=18, corner_radius=4,
                        fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
                        command=self._toggle_password).pack(anchor="w", pady=(10, 0))

        self.error = ctk.CTkLabel(body, text=" ", font=(FONT, 11),
                                  text_color=COLORS["danger"])
        self.error.pack(anchor="w", pady=(8, 0))

        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", pady=(6, 0))
        make_button(row, "取消", self.destroy, "outline",
                    width=96, height=36).pack(side="right", padx=(8, 0))
        make_button(row, "保存", self._save, "primary",
                    width=110, height=36).pack(side="right")

        self.bind("<Return>", lambda e: self._save())
        self.finalize()
        self.after(120, self._focus_name)

    def _focus_name(self):
        if self.entries["name"].winfo_exists():
            self.entries["name"].focus_set()

    def _toggle_password(self):
        self.entries["password"].configure(show="" if self.show_var.get() else "•")

    def _save(self):
        name = self.entries["name"].get().strip()
        if not name:
            self.error.configure(text="名称不能为空")
            self.entries["name"].focus_set()
            return
        result = {key: ent.get().strip() for key, ent in self.entries.items()}
        self.destroy()
        if self.on_save is not None:
            self.on_save(result)


def ask_dialog(master, title, message, buttons, on_choice=None):
    """自绘确认框。

    buttons = [(key, 文案, 风格), ...]，点哪个就把 key 传给 on_choice。
    返回弹窗对象（一般用不到，测试时方便检查状态）。
    """
    dlg = BaseDialog(master, title)
    box = ctk.CTkFrame(dlg, fg_color="transparent")
    box.pack(fill="both", expand=True, padx=28, pady=24)

    ctk.CTkLabel(box, text=title, font=(FONT, 16, "bold"),
                 text_color=COLORS["text"]).pack(anchor="w")
    ctk.CTkLabel(box, text=message, font=(FONT, 12), text_color=COLORS["muted"],
                 wraplength=360, justify="left").pack(anchor="w", pady=(10, 20))

    def choose(key):
        dlg.destroy()
        if on_choice is not None:
            on_choice(key)

    dlg.choose = choose      # 供调用方/测试以编程方式触发某个按钮
    row = ctk.CTkFrame(box, fg_color="transparent")
    row.pack(fill="x")
    for key, text, kind in reversed(buttons):        # reversed：让第一个按钮排在最右
        make_button(row, text, lambda k=key: choose(k), kind,
                    width=104, height=34).pack(side="right", padx=(8, 0))

    dlg.finalize()
    return dlg
