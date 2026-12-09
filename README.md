# 码仓管家 · RepoMate

> 一站式 GitHub 仓库管理桌面工具：浏览仓库、本地提交上传、版本回退、历史版本下载、克隆项目。
> 纯 Python 标准库实现（tkinter + urllib），打包为单个 Windows exe，运行时无需安装任何第三方库。

- 中文名：**码仓管家**
- 英文名：**RepoMate**（`Repo` + `Mate`，寓意为仓库的得力伙伴）
- 版本：1.0.0
- 运行平台：Windows 10 / 11（Python 3.8+，打包后无需 Python）

---

## 一、需求对照

| 需求 | 实现方式 |
| --- | --- |
| 仓库已经建好，本地直接提交上传 | 「本地提交」页：选择本地目录 → 初始化/关联远程 → 填写说明 → 提交并推送 |
| 项目版本控制可回退 | 本地回退（`reset --hard` + 自动备份分支）、撤销提交（`revert`）、远程分支回退（GitHub API 改写分支指针） |
| 历史版本下载 | 「版本历史」页按提交下载 ZIP；「下载中心」可指定分支/Tag/SHA 下载 |
| 阅览仓库中的所有项目 | 「仓库浏览」页列出账号全部仓库，支持搜索、筛选（全部/我的/公开/私有/星标）、分页；详情页可看提交、分支、标签、文件内容 |
| 下载 GitHub 项目 / 自定义位置 | 「下载中心」支持 `owner/repo`、HTTPS、SSH 地址，自选目录，ZIP 或 Git 克隆两种方式 |
| 设置中心 | 「设置中心」：授权状态、OAuth Client ID、代理与清除 Git 代理、git.exe 路径、默认目录、操作习惯、运行日志 |
| 连接是否正常（排障） | 「网络诊断」页：一键检测 DNS、端口、HTTPS、代理配置与 git 数据通道，给出中文结论并可复制结果；不需要登录即可使用 |
| 授权：GitHub 登录或令牌 | 三种方式：浏览器 OAuth 授权（无需验证码，基于 Git 凭据管理器）、个人访问令牌（PAT）、设备流（自建 Client ID）；令牌用 Windows DPAPI 加密存储 |
| 打包 exe + UI | tkinter 自定义深色主题界面；`build_exe.bat` 一键打包为 `dist/RepoMate.exe`（单文件、无控制台、带图标） |

## 二、功能清单

**账号与授权**
- 浏览器登录（推荐）：一键打开默认浏览器完成 GitHub OAuth 授权，回环地址自动接收结果，**无需验证码、无需创建 OAuth App**；若本机 Git 已保存过 GitHub 凭据，可直接静默复用。
- 访问令牌登录：粘贴即验证，自动读取用户信息，支持「粘贴/Enter 提交」。
- 设备流（高级）：需要自建 OAuth App 并填写 Client ID，显示一次性验证码并轮询换取令牌，作为备选方案保留。
- 令牌保存在 `%APPDATA%\RepoMate\config.json`，使用 Windows DPAPI（当前用户）加密，退出登录可清除。
- 支持 HTTPS 代理；代理/抓包导致证书错误时可在设置中心临时关闭证书校验；403 限流、401 失效、404 无权限等错误均转为中文提示。

**仓库浏览**
- 仓库列表：搜索、全部/我的/公开/私有/星标筛选、按更新时间/创建时间/名称排序、分页。
- 仓库卡片展示语言、星标、分支数、默认分支、更新时间、体积、私有/归档/Fork 标识。
- 详情页：提交历史（分页加载）、分支与标签、文件浏览（逐级进入目录、在线预览文本内容、复制内容）。
- 一键跳转下载/克隆，并在浏览器打开对应仓库。

**本地提交上传**
- 自动检测目录是否为 Git 仓库，读取分支、远程地址、领先/落后提交数、改动清单。
- 目录尚未初始化时，点提交/关联会先询问并自动执行 `git init`，不再抛出 `fatal: not a git repository`。
- 未关联远程仓库时，「提交并推送」会提示改为仅提交到本地，避免推送失败。
- 没有新的改动时点「提交并推送」会直接推送已有提交，不会提示完就结束。
- 同步状态会明确显示「本地提交尚未推送到远程」，提示需要推送。
- 仓库缺少 `user.name/user.email` 时，提交前自动按当前 GitHub 账号写入本地身份配置。
- 支持初始化仓库、关联/修改远程仓库（可从账号仓库列表双击选择）、拉取、推送。
- 提交说明输入、`git add -A` 可选、提交后可自动推送。
- 本地历史：查看最近 40 条提交，支持「回退到此提交」（自动创建 `backup-时间戳` 分支保护原有 HEAD）与「撤销提交」（`revert`，安全地生成反向提交）。
- 所有 git 输出实时显示在「操作输出」面板，便于排查。
- **API 上传**：只走 `api.github.com`，把当前提交的内容直接写成远端提交，完全绕开 git 的 `github.com` 通道；适合公司网络/DNS 污染导致 `git push` 连不上、但接口能通的机器。推送失败且判定为网络问题时，会弹窗询问是否自动改用 API 上传。

**下载中心**
- 地址支持 `https://github.com/owner/repo`、`git@github.com:owner/repo.git`、`owner/repo`。
- 版本引用可填分支、Tag 或提交 SHA，留空取默认分支；可读取分支/标签列表选择。
- 两种方式：ZIP 归档（任意版本、无需 Git）与 Git 克隆（保留 `.git`，可选浅克隆）。
- 保存位置自定义，ZIP 自动解压并去除 GitHub 的顶层目录，重名时自动追加序号，避免覆盖。
- 实时进度条、下载日志、取消按钮；私有仓库自动携带令牌。

**设置中心**
- 账号状态、重新授权、退出登录、OAuth App Client ID、代理。
- 代理地址支持「自动检测本机代理」：扫描系统代理残留端口与 v2rayN(10809)、Clash(7890/7891/7897) 等常见端口，找到能访问 GitHub 的代理后自动填入，点「保存配置」即对 git 推送生效。
- git.exe 路径自动探测/浏览/一键检测，显示 Git 版本，未安装时给出下载入口。
- 显示 Git 全局 `http.proxy`/`https.proxy`（含「清除 Git 代理」），并可一键跳到「网络诊断」。
- 默认克隆目录、默认归档目录、推送前确认、自动 fetch。
- 一键打开配置目录/日志目录，内置日志查看（自动轮转，单文件 1 MB）。

**网络诊断**
- 进入页面后点「开始检测」才执行，也可以随时重测；结果按 通过/注意/失败 着色。
- 九项检查：Git 环境、Git 全局代理（含端口探测）、系统/环境代理、应用代理、DNS 解析、TCP 443、HTTPS `api.github.com`、HTTPS `github.com`、`git ls-remote` 数据通道。
- 结论直接指出原因并给出动作，例如「Git 全局代理 127.0.0.1:31181 指向的端口没有程序在监听 → 点清除 Git 代理」「证书校验失败 → 勾选跳过证书校验」「接口可用但 github.com 不通 → 检查代理分流规则」。
- 检测不需要登录；「复制结果」把整份报告（含时间、各项状态与建议）写入剪贴板，方便把机器发给他人排查。

## 三、目录结构

```
github/
├── main.py                  # 程序入口（DPI 适配、异常钩子）
├── repomate.spec            # PyInstaller 单文件打包配置
├── build_exe.bat            # 一键打包脚本（生成图标 → 安装 PyInstaller → 打包）
├── requirements.txt         # 运行时零依赖，仅打包需要 PyInstaller
├── README.md                # 本文件（方案设计 + 使用说明）
├── 需求.txt                 # 原始需求
├── assets/
│   ├── repomate.png         # 窗口图标（tools/make_icon.py 生成）
│   └── repomate.ico         # exe 图标（16/24/32/48/64/128/256）
├── tools/
│   └── make_icon.py         # 纯标准库绘制的图标生成器
└── app/
    ├── constants.py         # 应用常量、目录、默认路径
    ├── config.py            # JSON 配置中心（%APPDATA%\RepoMate\config.json）
    ├── secure.py            # 令牌加密（DPAPI，失败时退回混淆编码）
    ├── logger.py            # 文件日志（轮转 + 末尾读取）
    ├── api.py               # GitHub REST 客户端（urllib，含设备流）
    ├── browserlogin.py      # 浏览器 OAuth 登录（复用 Git 凭据管理器 GCM）
    ├── gitengine.py         # git 命令行封装（隐藏窗口、UTF-8、令牌临时注入）
    ├── netcheck.py          # 网络诊断（DNS/端口/HTTPS/代理/git 通道）
    ├── apipush.py           # 通过 GitHub API 上传提交（git 网络不通时的兜底）
    ├── downloader.py        # 地址解析、ZIP 下载解压、克隆
    └── ui/
        ├── theme.py         # 配色与 ttk 样式
        ├── components.py    # 卡片、按钮、滚动容器、表格、日志框、Toast
        ├── app.py           # 主窗口、侧边导航、页面路由、后台任务队列
        ├── view_login.py    # 授权登录
        ├── view_repos.py    # 仓库浏览
        ├── view_detail.py   # 仓库详情（提交/文件/分支/回退/下载）
        ├── view_workspace.py# 本地提交与本地版本回退
        ├── view_download.py # 下载中心
        ├── view_diag.py     # 网络诊断
        └── view_settings.py # 设置中心
```

## 四、快速开始

### 源码运行

```bat
python main.py
```

要求 Python 3.8+（tkinter 随官方安装包自带），无需 `pip install` 任何依赖。

### 打包 exe

```bat
build_exe.bat
```

或手动执行：

```bat
python tools\make_icon.py
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --clean repomate.spec
```

产物：`dist\RepoMate.exe`（单文件，双击即用）。

## 五、授权配置说明

**方式一：浏览器登录（推荐，无需任何配置）**

1. 打开「授权登录 → 浏览器登录」，点击「打开浏览器登录 GitHub」。
2. 程序调用本机 Git 凭据管理器（Git for Windows 自带 GCM），打开默认浏览器进入 GitHub 授权页。
3. 在浏览器中点击 **Authorize**，授权结果通过本机回环地址回调，程序自动登录并读取账号信息。

> 全程不需要输入验证码，也不需要创建 OAuth App。令牌由 GCM 保存一份，RepoMate 再用 DPAPI 加密保存一份。
> 如果本机之前推送过 GitHub 代码，登录页的「使用本机已保存凭据」可直接复用已有授权，免浏览器。
> 若浏览器授权失败，可在命令行执行一次 `git ls-remote https://github.com/<你的用户名>/<仓库>.git` 完成 Git 凭据登录后重试。

**方式二：个人访问令牌**

1. 打开 <https://github.com/settings/tokens/new>，勾选 `repo`（私有仓库读写）与 `read:user`。
2. 生成后复制 `ghp_...` 或 `github_pat_...` 开头的令牌。
3. 在「授权登录 → 访问令牌」粘贴并点击「验证并登录」。

**方式三：GitHub 设备流（高级备选）**

1. GitHub → Settings → Developer settings → OAuth Apps → New OAuth App，回调地址可留空。
2. 把生成的 **Client ID** 填入登录页「设备流」输入框（或设置中心）。
3. 点击「获取验证码」，验证码会自动复制并打开 <https://github.com/login/device>，登录并输入验证码即可。

> 设备流无需 Client Secret，适合内网等无法回调本机地址的环境；日常使用浏览器登录更省事。

**证书与代理**

如出现 `HTTPS 证书校验失败`（常见于公司代理、抓包/加速软件），可在「设置中心 → 网络与代理」勾选「跳过 HTTPS 证书校验」后重试；该选项会降低连接安全性，仅在必要时临时开启。

如果 git 操作报 `Failed to connect to 127.0.0.1 port xxxxx`，通常是 Git 全局配置里残留了已失效的代理（常见于关闭加速/抓包软件之后）。设置中心「网络」会显示当前 Git 全局的 `http.proxy` / `https.proxy`，点击「清除 Git 代理」即可移除；程序在推送、拉取遇到此类连接失败时，也会自动不经过代理直连重试一次。

## 六、版本回退语义

| 场景 | 实现 | 影响范围 |
| --- | --- | --- |
| 本地回退 | `git reset --hard <sha>`，并自动创建 `backup-YYYYmmdd-HHMMSS` 分支保存原 HEAD | 仅本地工作区；之后需推送（必要时强制推送）才会更新远程 |
| 撤销某次提交 | `git revert <sha>` 生成反向提交 | 只新增提交，不改写历史，可直接推送 |
| 远程回退 | `PATCH /repos/{o}/{r}/git/refs/heads/{branch}`（force） | 改写远程分支历史，协作者需重新同步 |

> 提示：远程回退会丢失被覆盖分支的历史指针（提交对象仍可凭 SHA 找回），界面中已做二次确认与风险说明。

## 七、安全与隐私

- 所有配置仅保存在本机 `%APPDATA%\RepoMate\config.json`，不上传任何服务器。
- 令牌通过 Windows DPAPI 加密（绑定当前 Windows 用户），换用户或换机器无法解密。
- 日志只记录操作与错误信息，不记录令牌明文。
- git 操作通过 `git -c http.extraheader=...` 临时注入令牌，不写入 remote 地址、`.git/config` 或命令历史。
- HTTP 重定向到非 GitHub 域名时会自动移除 `Authorization` 头。

## 八、常见问题

**Q：提示「未检测到 Git」？**
A：本地提交/推送/克隆依赖 Git。安装 [Git for Windows](https://git-scm.com/download/win) 后到设置中心点击「自动检测」即可；不装 Git 也可以使用 ZIP 归档下载。

**Q：推送/拉取失败 403？**
A：令牌缺少 `repo` 权限，或仓库不是当前账号所有；重新生成令牌并勾选 `repo`。

**Q：GitHub 接口提示频率用尽？**
A：未登录状态的公开 API 每小时仅 60 次。登录后为 5000 次/小时，界面右下角会显示剩余次数。

**Q：推送失败但不知道卡在哪一步？**
A：打开左侧「网络诊断」，点「开始检测」。它会逐项说明是 DNS、端口、HTTPS、代理还是 git 通道出问题，并给出处理动作；点「复制结果」可把整份报告发给他人协助排查，检测无需登录。

**Q：诊断显示「本机无法访问 GitHub」怎么办？**
A：说明当前网络到 github.com 不通，推送一定失败。先启动代理/VPN，再到「设置中心 → 网络与代理」点「自动检测本机代理」：程序会尝试系统代理残留端口与 v2rayN(10809)、Clash(7890) 等常见端口，找到可用代理后自动填入，点「保存配置」再推送。也可以手动填入 `http://127.0.0.1:端口`。

**Q：清掉 Git 代理后仍然推送失败？**
A：Git 不读取 Windows 系统代理设置，必须显式配置。要么在代理软件里开启 TUN/全局模式，要么在本程序「设置中心 → 网络与代理」填写代理地址（本程序会用 `-c http.proxy=...` 直接传给 git）。

**Q：网络怎么都连不上 github.com，还能上传吗？**
A：可以。在「本地提交」页点「API 上传」（或推送失败后按提示改用），程序会通过 `api.github.com` 把当前提交的所有文件逐个比对后直接写成远端提交，不依赖 git 传输。上传完成后会把本地分支对齐到远端；网络恢复后点「拉取远程」即可继续用普通推送。

**Q：推送时报 `Failed to connect to 127.0.0.1 port ...`？**
A：本机 Git 全局配置里残留了失效代理。打开「设置中心 → 网络与代理」，点「清除 Git 代理」后重新推送即可；程序遇到这类失败时也会自动直连重试一次。

**Q：下载的 ZIP 解压后为什么没有 `.git`？**
A：ZIP 归档只包含源码快照，不含版本库。需要继续提交请选择「Git 克隆」。

**Q：界面字体很小/很大？**
A：程序已声明 DPI 感知，会根据系统缩放自动调整；如仍有异常可在系统显示设置中调整为推荐缩放比例。

## 九、开发约定

- 所有耗时操作通过 `App.run_task` 在后台线程执行，结果经队列回到 UI 线程，避免界面卡顿。
- 网络层统一抛出 `GitHubError`，UI 只负责展示中文信息。
- 新增页面：继承 `tk.Frame`，实现 `on_show(**kwargs)` / `on_hide()` / `on_logout()`，在 `App._register_pages` 注册即可。
