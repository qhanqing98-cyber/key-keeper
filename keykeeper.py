# -*- coding: utf-8 -*-
"""
keykeeper.py — 本地密码保管箱
================================
原理一句话：
  用「主密码 + 随机盐」通过 PBKDF2 派生出一把 256 位密钥，
  再用这把密钥以 Fernet(AES-128-CBC + HMAC) 算法把所有账号
  加密成 vault.dat 文件。主密码本身不落盘，只存校验用的密文，
  输错主密码 = 解密失败 = 进不去。

数据流：
  主密码 ──PBKDF2──▶ 密钥 key
  账号列表(list[dict]) ──json序列化──▶ 字节 ──Fernet加密──▶ vault.dat
  打开软件：vault.dat ──Fernet解密──▶ json ─▶ 内存列表 ─▶ 界面表格
"""

import base64
import json
import os
import tkinter as tk
from tkinter import ttk, messagebox

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

# ---------- 路径常量：数据文件永远放在本脚本同目录 ----------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
VAULT_PATH = os.path.join(APP_DIR, "vault.dat")   # 加密数据库
PBKDF2_ITERATIONS = 600_000                        # 迭代次数，越高越抗暴力破解


# ================= 加密层（纯函数，与界面无关） =================

def derive_key(password: str, salt: bytes) -> bytes:
    """把『主密码 + 盐』揉成一把 32 字节密钥（Fernet 要求 base64 格式）。

    PBKDF2 会把密码和盐反复混合 60 万次，让暴力猜测变得极慢。
    """
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),   # 内部用的哈希算法
        length=32,                   # 产出 32 字节 = 256 位密钥
        salt=salt,                   # 随机盐，让相同密码产生不同密钥
        iterations=PBKDF2_ITERATIONS,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def create_vault(password: str) -> None:
    """首次使用：生成随机盐，加密一个空的账号列表并写入 vault.dat。"""
    salt = os.urandom(16)  # 16 字节密码学安全随机数
    key = derive_key(password, salt)
    token = Fernet(key).encrypt(json.dumps([], ensure_ascii=False).encode("utf-8"))
    with open(VAULT_PATH, "wb") as f:
        f.write(salt + token)  # 文件结构：前16字节盐 + 后面密文


def load_entries(password: str) -> list:
    """用主密码解密 vault.dat，返回账号列表；密码错则抛 InvalidToken。"""
    with open(VAULT_PATH, "rb") as f:
        blob = f.read()
    salt, token = blob[:16], blob[16:]           # 拆出盐和密文
    key = derive_key(password, salt)             # 用同样的方式重新派生密钥
    data = Fernet(key).decrypt(token)            # 密码错 → 这里直接抛异常
    return json.loads(data.decode("utf-8"))


def save_entries(password: str, entries: list) -> None:
    """把最新的账号列表整体重新加密写回磁盘（全量覆盖，简单可靠）。"""
    with open(VAULT_PATH, "rb") as f:
        salt = f.read(16)                        # 盐保持不变，只换密文
    key = derive_key(password, salt)
    token = Fernet(key).encrypt(json.dumps(entries, ensure_ascii=False).encode("utf-8"))
    # 先写临时文件再改名，防止写到一半断电把数据弄坏
    tmp = VAULT_PATH + ".tmp"
    with open(tmp, "wb") as f:
        f.write(salt + token)
    os.replace(tmp, VAULT_PATH)


# ================= 界面层 =================

class EntryDialog(tk.Toplevel):
    """添加/编辑账号的弹窗。modal=True：弹窗没关前主窗口不可操作。"""

    def __init__(self, master, title, entry=None):
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.result = None  # 点保存后存放结果 dict；取消则为 None

        self.vars = {
            "name": tk.StringVar(value=entry.get("name", "") if entry else ""),
            "username": tk.StringVar(value=entry.get("username", "") if entry else ""),
            "password": tk.StringVar(value=entry.get("password", "") if entry else ""),
            "note": tk.StringVar(value=entry.get("note", "") if entry else ""),
        }

        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)
        labels = [("名称*", "name"), ("用户名", "username"),
                  ("密码", "password"), ("备注", "note")]
        self.pw_entry = None
        for i, (text, key) in enumerate(labels):
            ttk.Label(frm, text=text).grid(row=i, column=0, sticky="e", pady=4, padx=(0, 8))
            e = ttk.Entry(frm, textvariable=self.vars[key], width=34)
            if key == "password":
                e.configure(show="*")  # 密码框默认打点显示
                self.pw_entry = e
            e.grid(row=i, column=1, pady=4)

        self.show_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="显示密码", variable=self.show_var,
                        command=lambda: self.pw_entry.configure(
                            show="" if self.show_var.get() else "*")
                        ).grid(row=4, column=1, sticky="w")

        btn = ttk.Frame(frm)
        btn.grid(row=5, column=0, columnspan=2, pady=(10, 0))
        ttk.Button(btn, text="保存", command=self.on_save).pack(side="left", padx=4)
        ttk.Button(btn, text="取消", command=self.destroy).pack(side="left", padx=4)

        self.bind("<Return>", lambda e: self.on_save())
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()      # 抢占焦点：模态弹窗
        self.transient(master)
        # 打开后光标自动落在第一个输入框
        frm.grid_slaves(row=0, column=1)[0].focus_set()

    def on_save(self):
        name = self.vars["name"].get().strip()
        if not name:
            messagebox.showwarning("提示", "名称不能为空", parent=self)
            return
        self.result = {k: v.get().strip() for k, v in self.vars.items()}
        self.destroy()


class KeyKeeperApp(tk.Tk):
    """主窗口：先登录，登录成功后切换到账号表格。"""

    def __init__(self):
        super().__init__()
        self.title("KeyKeeper — 本地密码保管箱")
        self.geometry("640x420")
        self.minsize(560, 360)

        self.master_password = None  # 登录成功后保存在内存里，用于每次修改后重新加密
        self.entries = []            # 当前全部账号（内存中，明文）

        container = ttk.Frame(self)
        container.pack(fill="both", expand=True)
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)
        self.container = container

        self.login_frame = None
        self.main_frame = None
        self.build_login()

    # ---------- 登录界面 ----------
    def build_login(self):
        self.login_frame = ttk.Frame(self.container, padding=40)
        self.login_frame.grid(row=0, column=0, sticky="nsew")

        first_time = not os.path.exists(VAULT_PATH)
        ttk.Label(self.login_frame, text="🔐 KeyKeeper",
                  font=("Microsoft YaHei UI", 18, "bold")).pack(pady=(20, 4))
        ttk.Label(self.login_frame,
                  text="首次使用，请设置主密码" if first_time else "输入主密码解锁",
                  ).pack(pady=(0, 16))

        self.pw1_var = tk.StringVar()
        self.pw2_var = tk.StringVar()
        ttk.Label(self.login_frame, text="主密码").pack()
        e1 = ttk.Entry(self.login_frame, textvariable=self.pw1_var,
                       show="*", width=28, justify="center")
        e1.pack(pady=2)
        e1.focus_set()

        if first_time:
            ttk.Label(self.login_frame, text="确认主密码").pack(pady=(8, 0))
            ttk.Entry(self.login_frame, textvariable=self.pw2_var,
                      show="*", width=28, justify="center").pack(pady=2)

        btn_text = "创建保管箱" if first_time else "解锁"
        ttk.Button(self.login_frame, text=btn_text,
                   command=self.on_login).pack(pady=16)
        self.bind("<Return>", lambda e: self.on_login())   # 回车=点按钮

        if first_time:
            ttk.Label(self.login_frame,
                      text="⚠️ 主密码没有任何找回手段，忘记 = 数据永久丢失",
                      foreground="#c0392b").pack()

    def on_login(self):
        pw = self.pw1_var.get()
        if not pw:
            messagebox.showwarning("提示", "请输入主密码")
            return

        if not os.path.exists(VAULT_PATH):          # ---- 首次：创建 ----
            if len(pw) < 6:
                messagebox.showwarning("提示", "主密码至少 6 位")
                return
            if pw != self.pw2_var.get():
                messagebox.showwarning("提示", "两次输入的密码不一致")
                return
            create_vault(pw)
        else:                                        # ---- 以后：校验 ----
            try:
                self.entries = load_entries(pw)
            except (InvalidToken, ValueError):
                messagebox.showerror("错误", "主密码错误，解锁失败")
                return

        self.master_password = pw
        self.unbind("<Return>")
        self.login_frame.destroy()
        self.build_main()

    # ---------- 主界面 ----------
    def build_main(self):
        self.main_frame = ttk.Frame(self.container)
        self.main_frame.grid(row=0, column=0, sticky="nsew")
        self.main_frame.rowconfigure(1, weight=1)
        self.main_frame.columnconfigure(0, weight=1)

        # 顶栏：搜索框 + 操作按钮
        top = ttk.Frame(self.main_frame, padding=8)
        top.grid(row=0, column=0, sticky="ew")
        ttk.Label(top, text="搜索:").pack(side="left")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.refresh_tree())
        ttk.Entry(top, textvariable=self.search_var, width=24).pack(side="left", padx=(4, 12))
        for text, cmd in [("➕ 添加", self.add_entry), ("✏️ 编辑", self.edit_entry),
                          ("🗑 删除", self.delete_entry), ("📋 复制账号", self.copy_username),
                          ("🔑 复制密码", self.copy_password)]:
            ttk.Button(top, text=text, command=cmd).pack(side="left", padx=3)

        # 表格：Treeview 三列 + 底部状态栏
        cols = ("name", "username", "note")
        self.tree = ttk.Treeview(self.main_frame, columns=cols, show="headings")
        for cid, text, w in [("name", "名称", 160), ("username", "用户名", 200),
                             ("note", "备注", 220)]:
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=w, anchor="w")
        self.tree.grid(row=1, column=0, sticky="nsew", padx=8)

        # 纵向滚动条
        sb = ttk.Scrollbar(self.main_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.grid(row=1, column=1, sticky="ns")

        self.status = ttk.Label(self.main_frame, text="", padding=(10, 4))
        self.status.grid(row=2, column=0, columnspan=2, sticky="w")
        self.refresh_tree()

    def refresh_tree(self):
        """按搜索框关键字过滤后重画表格。数据源始终是 self.entries。"""
        self.tree.delete(*self.tree.get_children())
        kw = self.search_var.get().lower() if hasattr(self, "search_var") else ""
        for i, ent in enumerate(self.entries):
            hay = f"{ent['name']} {ent['username']} {ent['note']}".lower()
            if kw and kw not in hay:
                continue
            # iid 用真实下标，点选行时能找回对应数据
            self.tree.insert("", "end", iid=str(i),
                             values=(ent["name"], ent["username"], ent["note"]))
        self.status.configure(text=f"共 {len(self.entries)} 条账号 · 主密码请牢记，无法找回")

    def selected_index(self):
        """当前选中行对应的 self.entries 下标；没选中返回 None。"""
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    # ---------- 四个操作 ----------
    def add_entry(self):
        dlg = EntryDialog(self, "添加账号")
        self.wait_window(dlg)              # 等弹窗关闭再继续
        if dlg.result:
            self.entries.append(dlg.result)
            save_entries(self.master_password, self.entries)
            self.refresh_tree()

    def edit_entry(self):
        idx = self.selected_index()
        if idx is None:
            messagebox.showinfo("提示", "请先在表格中选中一条账号")
            return
        dlg = EntryDialog(self, "编辑账号", self.entries[idx])
        self.wait_window(dlg)
        if dlg.result:
            self.entries[idx] = dlg.result
            save_entries(self.master_password, self.entries)
            self.refresh_tree()

    def delete_entry(self):
        idx = self.selected_index()
        if idx is None:
            messagebox.showinfo("提示", "请先在表格中选中一条账号")
            return
        name = self.entries[idx]["name"]
        if messagebox.askyesno("确认删除", f"确定删除「{name}」吗？"):
            self.entries.pop(idx)
            save_entries(self.master_password, self.entries)
            self.refresh_tree()

    def _copy(self, field, label):
        idx = self.selected_index()
        if idx is None:
            messagebox.showinfo("提示", "请先在表格中选中一条账号")
            return
        value = self.entries[idx][field]
        self.clipboard_clear()
        self.clipboard_append(value)
        self.status.configure(text=f"已复制{label}，30 秒后自动清空剪贴板")
        # 30 秒后：仅当剪贴板里仍是我们复制的值时才清空，
        # 避免误删用户在这期间自己复制的其它内容
        self.after(30_000, lambda: self._auto_clear(value))

    def _auto_clear(self, value):
        try:
            if self.clipboard_get() == value:
                self.clipboard_clear()
                self.status.configure(text="剪贴板已自动清空")
        except tk.TclError:
            pass  # 剪贴板为空或内容不可读，直接忽略

    def copy_username(self):
        self._copy("username", "用户名")

    def copy_password(self):
        self._copy("password", "密码")


if __name__ == "__main__":
    app = KeyKeeperApp()
    app.mainloop()
