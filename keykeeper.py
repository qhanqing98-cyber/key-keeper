# -*- coding: utf-8 -*-
"""
keykeeper.py — KeyKeeper 本地密码 & 文档保管箱
================================================================

一、它做什么
    跑在本机的单文件桌面程序：必须输入「主密码」才能进入。
    里面既能存账号密码，也能存 txt / md 文档，全部加密后写进 vault.dat。

二、加密原理（一句话）
    主密码 + 随机盐 --PBKDF2-SHA256(60 万次)--> 256 位密钥 key
    数据(dict) --JSON--> 字节 --Fernet(AES-128-CBC + HMAC)--> vault.dat
    主密码本身不落盘，只是用来派生密钥；密码错 = Fernet 校验失败 = 进不去。

三、vault.dat 文件结构
    [0:16]   16 字节随机盐（明文，用于派生密钥）
    [16:]    Fernet 密文（解密后是 UTF-8 的 JSON）
    解密出的 JSON：
        {
          "version": 2,
          "accounts": [{"name", "username", "password", "note"}],
          "docs":     [{"title", "fmt", "content", "created", "updated"}]
        }
    兼容旧版：旧文件解密出来是「账号列表」，normalize() 会自动升级成上面的结构。

四、界面（customtkinter 重写）
    LoginView  解锁 / 首次创建主密码
    MainView   左侧导航 + 右侧内容
        AccountsPage   账号卡片：搜索、添加、编辑、删除、复制（30 秒清空剪贴板）
        DocsPage       文档库：搜索、新建、导入、编辑、Markdown 预览、导出、删除
    文档的 Markdown 预览用 tkinter Text 的 tag 自己渲染，不额外依赖 markdown 库。

五、依赖
    pip install customtkinter cryptography      （建议装在项目内 .venv）
"""

import base64
import json
import os
import re
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

# ---------- 路径常量：数据文件永远放在本脚本同目录 ----------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
VAULT_PATH = os.path.join(APP_DIR, "vault.dat")   # 加密数据库
PBKDF2_ITERATIONS = 600_000                        # 迭代次数，越高越抗暴力破解
VAULT_VERSION = 2

# ---------- 主题：深色 + 单一强调色，所有控件统一从这里取色 ----------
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
}
FONT = "Microsoft YaHei UI"   # 中文界面字体
MONO = "Consolas"             # 代码块字体


# =====================================================================
# 一、加密层（纯函数，与界面完全无关）
# =====================================================================

def derive_key(password: str, salt: bytes) -> bytes:
    """把「主密码 + 盐」揉成一把 32 字节密钥（Fernet 要求 base64 格式）。

    PBKDF2 会把两者反复混合 60 万次，让暴力猜测变得极慢。
    盐是随机的，所以同一个密码在不同保管箱里得到的密钥完全不同。
    """
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,                 # 32 字节 = 256 位
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def create_vault(password: str) -> None:
    """首次使用：生成随机盐，把一个空数据结构加密写入 vault.dat。"""
    salt = os.urandom(16)
    payload = json.dumps(normalize(None), ensure_ascii=False).encode("utf-8")
    token = Fernet(derive_key(password, salt)).encrypt(payload)
    with open(VAULT_PATH, "wb") as f:
        f.write(salt + token)      # 文件 = 16 字节盐 + 密文


def load_vault(password: str) -> dict:
    """用主密码解密 vault.dat；密码错会抛 InvalidToken。

    返回的一定是 normalize() 之后的结构，旧版（列表）数据会被自动升级。
    """
    with open(VAULT_PATH, "rb") as f:
        blob = f.read()
    if len(blob) <= 16:
        raise ValueError("vault.dat 已损坏（长度不足）")
    salt, token = blob[:16], blob[16:]
    key = derive_key(password, salt)          # 同样的方式重新派生密钥
    data = Fernet(key).decrypt(token)         # 密码错 → 这里抛 InvalidToken
    return normalize(json.loads(data.decode("utf-8")))


def save_vault(password: str, data: dict) -> None:
    """把整份数据重新加密写回磁盘（全量覆盖，简单可靠）。"""
    with open(VAULT_PATH, "rb") as f:
        salt = f.read(16)                     # 盐保持不变，只换密文
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    token = Fernet(derive_key(password, salt)).encrypt(payload)
    # 先写临时文件再原子替换：写到一半断电也不会毁掉原数据
    tmp = VAULT_PATH + ".tmp"
    with open(tmp, "wb") as f:
        f.write(salt + token)
    os.replace(tmp, VAULT_PATH)


# =====================================================================
# 二、数据层：结构校验 + 旧版兼容
# =====================================================================

def now_str() -> str:
    return time.strftime("%Y-%m-%d %H:%M")


def normalize(raw) -> dict:
    """把任意历史数据揉成标准结构。

    - 旧版（v1）解密出来是 list[账号]，这里包成 {"accounts": [...], "docs": []}
    - 字段缺失、类型不对都补默认值，界面层就不用到处判空
    """
    if isinstance(raw, list):                     # 旧版数据
        raw = {"accounts": raw, "docs": []}
    if not isinstance(raw, dict):
        raw = {}

    accounts = []
    for a in raw.get("accounts") or []:
        if not isinstance(a, dict):
            continue
        accounts.append({k: str(a.get(k) or "") for k in ("name", "username", "password", "note")})

    docs = []
    for d in raw.get("docs") or []:
        if not isinstance(d, dict):
            continue
        fmt = "md" if str(d.get("fmt") or "").lower() == "md" else "txt"
        stamp = str(d.get("updated") or now_str())
        docs.append({
            "title": str(d.get("title") or "未命名文档"),
            "fmt": fmt,
            "content": str(d.get("content") or ""),
            "created": str(d.get("created") or stamp),
            "updated": stamp,
        })

    return {"version": VAULT_VERSION, "accounts": accounts, "docs": docs}


# =====================================================================
# 三、Markdown 渲染：把 md 文本翻译成 tkinter Text 的带样式片段
# =====================================================================

INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*|\[[^\]]+\]\([^)]+\))")


def setup_markdown_tags(box: tk.Text) -> None:
    """预先注册所有样式 tag。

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
    for m in INLINE_RE.finditer(text):
        if m.start() > pos:
            box.insert("end", text[pos:m.start()], tuple(base))
        token = m.group(0)
        if token.startswith("**"):
            box.insert("end", token[2:-2], tuple(base + ["bold"]))
        elif token.startswith("`"):
            box.insert("end", token[1:-1], ("code",))
        elif token.startswith("["):
            box.insert("end", re.match(r"\[([^\]]+)\]", token).group(1), tuple(base + ["link"]))
        else:
            box.insert("end", token[1:-1], tuple(base + ["italic"]))
        pos = m.end()
    if pos < len(text):
        box.insert("end", text[pos:], tuple(base))


def plain_snippet(text: str, limit: int = 70) -> str:
    """把 md 正文压成一行纯文字摘要，用于文档列表。"""
    s = re.sub(r"```.*?```", " ", text, flags=re.S)          # 去掉代码块
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)           # 链接只留文字
    s = re.sub(r"^[ \t]*(#{1,6}|[-*+>])[ \t]+", "", s, flags=re.M)   # 去掉行首标记
    s = re.sub(r"[`*_~]", "", s)                             # 去掉强调/代码符号
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit] + "…" if len(s) > limit else s


def render_markdown(box: tk.Text, text: str) -> None:
    """把 md 文本渲染进一个只读 tk.Text（支持标题/粗斜体/代码/引用/列表/分隔线）。"""
    box.configure(state="normal")
    box.delete("1.0", "end")

    lines = text.replace("\r\n", "\n").split("\n")
    in_code = False
    for line in lines:
        stripped = line.rstrip()

        # 代码围栏：``` 之间原样输出成代码块
        if stripped.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            box.insert("end", line + "\n", ("codeblock",))
            continue

        if not stripped.strip():                       # 空行
            box.insert("end", "\n")
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)   # 标题
        if m:
            level = min(len(m.group(1)), 3)
            _insert_inline(box, m.group(2), [f"h{level}"])
            box.insert("end", "\n")
            continue

        if re.fullmatch(r"\s*(---+|\*\*\*+|___+)\s*", stripped):   # 分隔线
            box.insert("end", "─" * 46 + "\n", ("hr",))
            continue

        if stripped.lstrip().startswith(">"):          # 引用
            _insert_inline(box, stripped.lstrip()[1:].strip(), ["quote"])
            box.insert("end", "\n")
            continue

        m = re.match(r"^\s*[-*+]\s+(.*)$", stripped)   # 无序列表
        if m:
            box.insert("end", "  •  ", ("bullet",))
            _insert_inline(box, m.group(1), ["bullet"])
            box.insert("end", "\n")
            continue

        m = re.match(r"^\s*(\d+[.)])\s+(.*)$", stripped)   # 有序列表
        if m:
            box.insert("end", f"  {m.group(1)}  ", ("ordered",))
            _insert_inline(box, m.group(2), ["ordered"])
            box.insert("end", "\n")
            continue

        _insert_inline(box, stripped, [])              # 普通段落
        box.insert("end", "\n")

    box.configure(state="disabled")


# =====================================================================
# 四、通用控件工厂 + 弹窗
# =====================================================================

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
    """统一风格按钮，避免每个地方重复写一堆配色参数。"""
    return ctk.CTkButton(master, text=text, command=command, width=width, height=height,
                         corner_radius=8, font=(FONT, 12), **BUTTON_STYLES[kind])


class BaseDialog(ctk.CTkToplevel):
    """所有弹窗的公共外壳：无边框阴影做不了，但可以居中 + 抢焦点 + 模态。"""

    def __init__(self, master, title):
        super().__init__(master)
        self.withdraw()                     # 先藏起来，摆好位置再显示，避免闪一下
        self.title(title)
        self.resizable(False, False)
        self.configure(fg_color=COLORS["bg"])
        self._parent = master
        self.result = None
        self.transient(master.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(10, self._popup)

    def _popup(self):
        """按内容大小算尺寸，再居中到父窗口上。"""
        self.update_idletasks()
        w, h = max(self.winfo_reqwidth(), 360), self.winfo_reqheight()
        top = self._parent.winfo_toplevel()
        x = top.winfo_rootx() + (top.winfo_width() - w) // 2
        y = top.winfo_rooty() + (top.winfo_height() - h) // 3
        self.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
        self.deiconify()
        self.lift()
        try:
            self.grab_set()                 # 模态：弹窗没关，主窗口不可点
        except tk.TclError:
            pass
        self.after(80, lambda: self.winfo_exists() and self.focus_force())


class AccountDialog(BaseDialog):
    """添加 / 编辑账号的表单弹窗。"""

    FIELDS = [("name", "名称 *", ""), ("username", "用户名 / 账号", ""),
              ("password", "密码", ""), ("note", "备注", "可选")]

    def __init__(self, master, title, entry=None):
        super().__init__(master, title)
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
        make_button(row, "取消", self.destroy, "outline", width=96, height=36).pack(side="right", padx=(8, 0))
        make_button(row, "保存", self._save, "primary", width=110, height=36).pack(side="right")

        self.bind("<Return>", lambda e: self._save())
        self.after(120, lambda: self.entries["name"].winfo_exists() and self.entries["name"].focus_set())

    def _toggle_password(self):
        self.entries["password"].configure(show="" if self.show_var.get() else "•")

    def _save(self):
        name = self.entries["name"].get().strip()
        if not name:
            self.error.configure(text="名称不能为空")
            self.entries["name"].focus_set()
            return
        self.result = {k: e.get().strip() for k, e in self.entries.items()}
        self.destroy()


def ask_dialog(master, title, message, buttons) -> str | None:
    """自绘确认框。buttons = [(key, 文案, 风格), ...]，返回被点按钮的 key。"""
    dlg = BaseDialog(master, title)
    box = ctk.CTkFrame(dlg, fg_color="transparent")
    box.pack(fill="both", expand=True, padx=28, pady=24)

    ctk.CTkLabel(box, text=title, font=(FONT, 16, "bold"),
                 text_color=COLORS["text"]).pack(anchor="w")
    ctk.CTkLabel(box, text=message, font=(FONT, 12), text_color=COLORS["muted"],
                 wraplength=360, justify="left").pack(anchor="w", pady=(10, 20))

    def choose(key):
        dlg.result = key
        dlg.destroy()

    row = ctk.CTkFrame(box, fg_color="transparent")
    row.pack(fill="x")
    for key, text, kind in reversed(buttons):        # reversed：让第一个按钮排在最右
        make_button(row, text, lambda k=key: choose(k), kind, width=104, height=34).pack(side="right", padx=(8, 0))

    master.wait_window(dlg)
    return dlg.result


# =====================================================================
# 五、登录界面
# =====================================================================

class LoginView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=COLORS["bg"])
        self.app = app
        self.first_time = not os.path.exists(VAULT_PATH)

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
                     text_color="#5d6678").pack(pady=(16, 0))

        self.pw1.bind("<Return>", lambda e: self.submit())
        if self.pw2 is not None:
            self.pw2.bind("<Return>", lambda e: self.submit())
        self.after(150, lambda: self.pw1.winfo_exists() and self.pw1.focus_set())

    def _toggle_password(self):
        char = "" if self.show_var.get() else "•"
        self.pw1.configure(show=char)
        if self.pw2 is not None:
            self.pw2.configure(show=char)

    def submit(self):
        pw = self.pw1.get()
        if not pw:
            self.error.configure(text="请输入主密码")
            return
        # unlock 成功会直接切到主界面（本控件随即销毁），失败返回错误文案
        err = self.app.unlock(pw, self.pw2.get() if self.pw2 is not None else "")
        if err:
            self.error.configure(text=err)
            self.pw1.focus_set()
            self.pw1.select_range(0, "end")


# =====================================================================
# 六、账号页
# =====================================================================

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
        for w in self.list.winfo_children():
            w.destroy()

        accounts = self.app.data["accounts"]
        kw = self.search.get().strip().lower()
        shown = 0
        for idx, ent in enumerate(accounts):
            hay = f'{ent["name"]} {ent["username"]} {ent["note"]}'.lower()
            if kw and kw not in hay:
                continue
            self._build_card(idx, ent)
            shown += 1

        if shown == 0:
            text = "没有匹配的账号" if kw else "还没有账号，点右上角「+ 添加账号」开始"
            ctk.CTkLabel(self.list, text=text, font=(FONT, 12),
                         text_color="#5d6678").pack(pady=50)
        self.count.configure(text=f"共 {len(accounts)} 条 · 显示 {shown} 条")

    def _build_card(self, idx, ent):
        card = ctk.CTkFrame(self.list, fg_color=COLORS["card"], corner_radius=12,
                            border_width=1, border_color=COLORS["border"])
        card.pack(fill="x", padx=2, pady=(0, 8))
        card.grid_columnconfigure(0, weight=1)

        info = ctk.CTkFrame(card, fg_color="transparent")
        info.grid(row=0, column=0, sticky="w", padx=18, pady=12)
        ctk.CTkLabel(info, text=ent["name"] or "（未命名）", font=(FONT, 14, "bold"),
                     text_color=COLORS["text"], anchor="w").pack(anchor="w")

        note = ent["note"] if len(ent["note"]) <= 60 else ent["note"][:60] + "…"
        sub = " · ".join(x for x in (ent["username"], note) if x)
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
        dlg = AccountDialog(self, "添加账号")
        self.wait_window(dlg)
        if dlg.result:
            self.app.data["accounts"].append(dlg.result)
            if self.app.persist():
                self.main.toast("账号已加入加密库")
            self.refresh()

    def edit_account(self, idx):
        dlg = AccountDialog(self, "编辑账号", dict(self.app.data["accounts"][idx]))
        self.wait_window(dlg)
        if dlg.result:
            self.app.data["accounts"][idx] = dlg.result
            if self.app.persist():
                self.main.toast("修改已保存")
            self.refresh()

    def delete_account(self, idx):
        name = self.app.data["accounts"][idx]["name"]
        choice = ask_dialog(self, "删除账号", f"确定删除「{name}」吗？删除后无法恢复。",
                            [("cancel", "取消", "outline"), ("yes", "删除", "danger")])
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


# =====================================================================
# 七、文档页
# =====================================================================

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
            return          # 编辑中不刷新列表，避免 index 错位
        for w in self.list.winfo_children():
            w.destroy()

        docs = self.app.data["docs"]
        kw = self.search.get().strip().lower()
        shown = 0
        for idx, doc in enumerate(docs):
            hay = f'{doc["title"]} {doc["content"]}'.lower()
            if kw and kw not in hay:
                continue
            self._build_card(idx, doc)
            shown += 1

        if shown == 0:
            text = "没有匹配的文档" if kw else "还没有文档，点右上角「+ 新建文档」"
            ctk.CTkLabel(self.list, text=text, font=(FONT, 12),
                         text_color="#5d6678").pack(pady=50)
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
                     font=(FONT, 10), text_color="#5d6678", anchor="w").pack(anchor="w", pady=(4, 0))

        acts = ctk.CTkFrame(card, fg_color="transparent")
        acts.grid(row=0, column=2, sticky="e", padx=(8, 14))
        make_button(acts, "打开", lambda: self.open_doc(idx), "outline",
                    width=64, height=30).pack(side="left", padx=2)
        make_button(acts, "删除", lambda: self.delete_doc(idx), "danger_ghost",
                    width=62, height=30).pack(side="left")

        # 点卡片空白处也能打开
        for w in (card, body):
            w.bind("<Button-1>", lambda e, i=idx: self.open_doc(i))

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
        for enc in ("utf-8-sig", "utf-8", "gbk"):
            try:
                text = raw.decode(enc)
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
        choice = ask_dialog(self, "删除文档", f"确定删除「{title}」吗？删除后无法恢复。",
                            [("cancel", "取消", "outline"), ("yes", "删除", "danger")])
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
        make_button(top, "← 返回", self.go_back, "ghost", width=70, height=34).pack(side="left")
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
        make_button(acts, "导出", self.export_doc, "outline", width=64, height=32).pack(side="left", padx=3)
        self.preview_btn = make_button(acts, "预览", self.toggle_preview, "outline",
                                       width=64, height=32)
        self.preview_btn.pack(side="left", padx=3)
        make_button(acts, "保存", self.save, "primary", width=68, height=32).pack(side="left", padx=3)
        make_button(acts, "删除", self.delete_doc, "danger_ghost",
                    width=62, height=32).pack(side="left", padx=3)

        if self.doc["fmt"] != "md":
            self.preview_btn.configure(state="disabled")

        # --- 元信息 ---
        self.meta = ctk.CTkLabel(self, text="", font=(FONT, 10), text_color="#5d6678")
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
        self.preview.configure(yscrollcommand=self.preview_sb.set, state="disabled")
        setup_markdown_tags(self.preview)
        self.preview.grid_remove()
        self.preview_sb.grid_remove()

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
                self.toggle_preview()          # 纯文本没有可渲染的东西，退回编辑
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
        choice = ask_dialog(self, "删除文档", f"确定删除「{title}」吗？删除后无法恢复。",
                            [("cancel", "取消", "outline"), ("yes", "删除", "danger")])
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
            choice = ask_dialog(self, "未保存的修改", "这篇文档还有没保存的改动。",
                                [("cancel", "取消", "outline"),
                                 ("discard", "放弃修改", "ghost"),
                                 ("save", "保存并返回", "primary")])
            if choice is None or choice == "cancel":
                return
            if choice == "save" and not self.save(quiet=True):
                return
        elif not content and title in ("", "未命名文档"):
            # 新建后什么都没写就返回：直接丢掉这条空文档，别留垃圾
            self.app.data["docs"].pop(self.idx)
            self.app.persist()
            self.page.show_list()
            return

        self.page.show_list()


# =====================================================================
# 八、主界面：左侧导航 + 内容区
# =====================================================================

class MainView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=COLORS["bg"])
        self.app = app
        self._toast_job = None
        self.pages = {}
        self.nav_buttons = {}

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

        self.toast_label = ctk.CTkLabel(self, text="", font=(FONT, 12),
                                        fg_color=COLORS["card"], corner_radius=8,
                                        text_color=COLORS["accent"], height=30)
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
                     text_color="#5d6678").pack(anchor="w", pady=(2, 0))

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
        for k, btn in self.nav_buttons.items():
            active = k == key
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
        """30 秒后清空剪贴板；但若用户中途复制了别的内容就不动它。"""
        if not self.winfo_exists():      # 期间可能已经锁定并销毁了当前界面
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


# =====================================================================
# 九、应用根窗口
# =====================================================================

class KeyKeeperApp(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=COLORS["bg"])
        self.title("KeyKeeper · 本地密码保管箱")
        self.minsize(960, 620)
        self._center(1120, 720)

        self.master_password = None
        self.data = normalize(None)
        self.login_view = None
        self.main_view = None
        self.lock()

    def _center(self, w, h):
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{max((sw - w) // 2, 0)}+{max((sh - h) // 3, 0)}")

    # ---------- 界面切换 ----------
    def lock(self):
        """锁定：清掉内存里的明文数据和主密码，回到登录页。"""
        self.master_password = None
        self.data = normalize(None)
        for w in self.winfo_children():
            w.destroy()
        self.main_view = None
        self.login_view = LoginView(self, self)
        self.login_view.pack(fill="both", expand=True)

    def unlock(self, password, confirm):
        """校验/创建保管箱。成功返回 None 并切到主界面，失败返回错误文案。"""
        first_time = not os.path.exists(VAULT_PATH)
        try:
            if first_time:
                if len(password) < 6:
                    return "主密码至少 6 位"
                if password != confirm:
                    return "两次输入的密码不一致"
                create_vault(password)
                data = normalize(None)
            else:
                data = load_vault(password)
        except InvalidToken:
            return "主密码错误，解锁失败"
        except (ValueError, json.JSONDecodeError):
            return "vault.dat 损坏或格式异常"
        except OSError as e:
            return f"读取 vault.dat 失败：{e}"

        self.master_password = password
        self.data = data
        for w in self.winfo_children():
            w.destroy()
        self.login_view = None
        self.main_view = MainView(self, self)
        self.main_view.pack(fill="both", expand=True)
        return None

    # ---------- 持久化 ----------
    def persist(self) -> bool:
        """把内存数据整体加密写盘；失败就弹错误，调用方按返回值决定是否刷新。"""
        try:
            save_vault(self.master_password, self.data)
            return True
        except (OSError, ValueError) as e:
            messagebox.showerror("保存失败", f"写入 vault.dat 失败：\n{e}", parent=self)
            return False


if __name__ == "__main__":
    app = KeyKeeperApp()
    app.mainloop()
