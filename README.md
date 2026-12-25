# KeyKeeper — 本地密码 & 文档保管箱

一个单文件的本地加密保管箱（Python + customtkinter 桌面界面），**必须输入主密码才能进入**。
里面既能存账号密码，也能存 `txt / md` 文档（带 Markdown 预览），所有内容只加密保存在本机。

## 特性

- **主密码解锁**：PBKDF2-HMAC-SHA256（60 万次迭代）+ 随机盐派生 256 位密钥，主密码不落盘、不可找回
- **Fernet 加密**（AES-128-CBC + HMAC-SHA256）：全部数据加密存进 `vault.dat`，密码错直接拒绝
- **账号管理**：添加 / 编辑 / 删除 / 实时搜索，复制账号或密码后 **30 秒自动清空剪贴板**
- **文档库**：新建 / 导入 `txt / md` / 编辑 / 实时搜索 / 删除，Markdown 预览（标题、粗斜体、代码块、引用、列表、链接）
- **文档导出**：可导出为明文 `.txt / .md` 文件（导出物不再受加密保护）
- **数据兼容**：旧版（只有账号列表）的 `vault.dat` 会被自动升级，无需手动迁移
- **原子写入**：先写临时文件再替换，断电不会损坏数据

## 运行环境

- Python 3.10+（需带 tkinter，Windows 官方安装包默认自带）
- `customtkinter`、`cryptography`

依赖只装在项目自己的虚拟环境里，不污染系统 Python：

```bash
python -m venv .venv
.venv\Scripts\pip install customtkinter cryptography
```

## 使用

```bash
.venv\Scripts\python keykeeper.py
```

或 Windows 下双击 `启动密码保管箱.bat`（自动使用 `.venv`，无黑窗口）。

1. 首次启动 → 设置主密码（生成 `vault.dat`）
2. 之后每次启动 → 输入主密码解锁
3. 左侧切换「账号管理 / 文档库」，顶部搜索框实时过滤，右下角「锁定」回到登录页

## 加密原理

```
主密码 ──PBKDF2-SHA256(随机盐, 60万次迭代)──▶ 256 位密钥
{账号, 文档} ──JSON──▶ Fernet(AES+HMAC) 加密──▶ vault.dat
```

- `vault.dat` 结构：`前 16 字节随机盐 + Fernet 密文`
- 密文内部是 JSON：`{"version": 2, "accounts": [...], "docs": [...]}`
- 主密码不存储在任何地方；安全完全取决于主密码强度（建议 12 位以上混合字符）

## 项目结构

```
keykeeper.py        全部逻辑：加密层 / 数据层 / Markdown 渲染 / 界面
启动密码保管箱.bat  双击启动（走 .venv）
vault.dat           加密数据库（不在 Git 中）
README.md
```

代码内部分层：

| 区块 | 作用 |
| --- | --- |
| 加密层 | `derive_key` / `create_vault` / `load_vault` / `save_vault`，与界面无关 |
| 数据层 | `normalize()` 统一结构，兼容旧版数据 |
| Markdown | `render_markdown()` 用 tkinter Text 的 tag 渲染，无第三方依赖 |
| 界面 | `LoginView` / `MainView` / `AccountsPage` / `DocsPage` / `DocEditor` |

## ⚠️ 注意

- **主密码没有任何找回手段**，忘记 = 删除 `vault.dat` 重新开始
- `vault.dat` 已在 `.gitignore` 中排除，**切勿手动提交到 Git 或公开网盘**（会给攻击者留下离线爆破目标）
- 文档「导出」得到的是明文文件，请自行保管
- 换电脑迁移：拉取代码 + 用安全渠道（加密 U 盘 / 私人网盘）拷贝 `vault.dat`

## License

MIT
