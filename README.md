# AI Library · 深圳图书馆借书助手

在深圳找一本纸质书，常常要分别查全市馆藏、南图配送和网点自取。查到书以后，还得确认能不能借、在哪里取。AI Library 把这些步骤放进 Codex 的一段对话里。

## 安装

电脑需要有 Node.js（含 `npx`）和 Python。查书支持 Python 3.9 及以上，登录需要 Python 3.10 及以上。

如果你有私有仓库访问权限，并已配置 GitHub SSH，用仓库地址安装。

```sh
npx skills add git@github.com:Norcy/ai-library.git --skill ai-library --agent codex --global
```

如果拿到的是分享压缩包，先解压，再进入 `ai-library` 文件夹的上一级目录安装。

```sh
npx skills add ./ai-library --skill ai-library --agent codex --global
```

从分享包安装无需访问 GitHub 仓库。

## 在 Codex 里使用

安装后，在 Codex 输入 `$ai-library`，然后说你想查或借哪本书。

| 能做什么 | 可以这样说 |
| --- | --- |
| 按书名、作者或 ISBN 查深圳公共图书馆的纸质馆藏 | 《海底两万里》在深圳哪些图书馆有馆藏？ |
| 查可外借馆藏和可选取书点，或预借到指定网点 | 《时间简史》能不能在南山区的网点自取？ |
| 查询南山图书馆配送目录，预借一本或多本书到家 | 帮我从南山图书馆借一本《昆虫记》，配送到家。 |
| 查配送和自取订单，取消符合条件的自取预借 | 查我的自取订单，看看哪些还能取消。 |

查目录无需登录。第一次需要登录时，Skill 会自动准备浏览器并打开图书馆官网，你只需用自己的读者账号登录。之后会优先复用本机保存的会话。Mac 用户也可以选择启用 MyAPIKey，在自己的钥匙串保存账号密码以便自动登录。
