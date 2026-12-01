# AI Library Skill

查深圳公共图书馆纸质馆藏、办理南图配送和网点自取。源码仓库保持私有，可以单独分享 `ai-library` Skill 目录。

把目录放在 `~/.agents/skills/ai-library`，在本机 Codex 里说「查这本书在深圳哪里能借」。`scripts/ai-library` 也可以直接运行。首次登录需在终端运行一次 `scripts/setup.sh`，用 Python 3.10 或更新版本配置浏览器依赖。

```sh
skill="$HOME/.agents/skills/ai-library"
"$skill/scripts/ai-library" find '书名、作者或 ISBN'
"$skill/scripts/ai-library" login
"$skill/scripts/ai-library" login --pickup
```

两项服务的官方会话独立保存，令牌有效时可直接使用。遇到会话过期，可加 `--reuse` 先尝试使用已保存的官方浏览器状态，过程可能短暂打开浏览器。官网仍要求认证时，请在弹出的页面完成。账号密码可以只在官网输入，也可以在本机终端运行 `scripts/credentials.command`，隐藏输入并存入 MyAPIKey。已有条目会保留。服务名为 `AI_LIBRARY_ACCOUNT` 和 `AI_LIBRARY_PASSWORD`，账户为 `default`。登录带 `--keychain` 时先复用现有会话，必需时用已保存凭据提交一次官网表单。官网要求验证时由用户本人完成，钥匙串锁定时停止读取。会话和预借记录默认在 `~/.shenzhen-library-ai`。

```sh
"$skill/scripts/ai-library" borrow --record-id 书目编号
"$skill/scripts/ai-library" pickup-preview 书目编号 --point '取书点'
"$skill/scripts/ai-library" orders --pickup
```

查书与预览均为只读。配送加 `--submit`、自取用 `pickup-submit` 才会提交。提交结果不明时先查官网订单，确认没有有效预借后再处理本地的待核验记录，避免重复申请。
