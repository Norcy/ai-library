# 安装 AI Library

需要 Apple 芯片 Mac、macOS 14 或更高版本和网络连接。解压发布 ZIP，在终端运行解压目录中的 `install.command`。可以把文件拖到终端补全路径。安装到当前用户目录，无需管理员权限。此版尚未通过 Apple 公证，分发时请把 ZIP 和 SHA-256 校验文件一起发给使用者。

```sh
/bin/sh "/路径/AI Library/install.command"
```

要同时安装 Codex Skill，在命令末尾加 `--skill`。安装后在本机 Codex 的新对话里可以说「查《书名》在深圳哪里能借」。

```sh
"$HOME/.local/bin/ai-library" find '书名'
```

用 `login` 登录南图配送，用 `login --pickup` 登录图书馆之城。首次登录会下载浏览器，请在打开的图书馆官方页面输入自己的读者证和验证码。登录会话只保存在当前用户目录。

配送订单用 `orders` 查询，自取用 `orders --pickup` 查询。用 `--help` 查看各项命令。`borrow --submit` 和 `pickup-submit` 会真实申请；检查书和取书方式后再执行。
