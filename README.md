# AI Library

## 安装

安装门槛是 Apple 芯片 Mac、macOS 14 或更高版本以及网络连接。发布 ZIP 内附安装说明和可选的 Codex Skill，使用者无需访问源码仓库。

开发者在装有 Python 3.13 的 macOS 上准备构建环境，再生成 `dist/` 下的安装包和 SHA-256 校验文件。

```sh
python3.13 -m venv /tmp/ai-library-release-env
/tmp/ai-library-release-env/bin/python -m pip install -r release/requirements.txt
AI_LIBRARY_BUILD_PYTHON=/tmp/ai-library-release-env/bin/python ./release/build-macos.sh
```

以下示例从仓库运行。已安装的使用者可把 `python3 library.py` 换成 `"$HOME/.local/bin/ai-library"`。

## 查书

```sh
python3 library.py find '书名、作者或 ISBN'
```

一次查询会返回全市纸本馆藏和南图配送书目，可加 `--page 2` 翻页。先选版本，再用全市书目的编号查询自取网点，或用南图配送书目的编号查看送书到家的候选版本。书目命中只表示目录里有记录。

## 图书馆之城网点自取

使用 `python3 library.py pickup-search '书名或 ISBN'` 查深圳纸本目录，必要时加 `--page 2`。用返回的 `recordId` 查馆藏和取书点。

```sh
python3 library.py login --pickup
python3 library.py pickup-preview 书目编号
python3 library.py pickup-preview 书目编号 --point 取书点编号
```

登录依赖 Playwright 和 Chromium。已登录且会话仍有效，可以直接预览。预览分别显示可外借馆藏和官网为该版本提供的取书点。指定取书点后会校验它是否仍在可选名单中，停在正式预借前。

确认要真实预借后才使用以下命令。提交会从官网有效列表核对取书点；取消会核对有效列表及历史状态。

```sh
python3 library.py pickup-submit 书目编号 --point 取书点编号
python3 library.py pickup-cancel 书目编号
```

待受理或文献准备中的申请可由读者取消。提交结果不明时，先查官网预借记录。确认没有有效申请后，才可删除本地 `pickup-orders/书目编号.pending` 标记并重试。该目录在 `LIBRARY_STATE_DIR` 下，默认位于 `~/.shenzhen-library-ai`。

## 南图快递到家

用 `find` 返回的南图书目编号预览。指定多册时，会用账号保存的同一个收货地址合单，提交后逐册核对官网记录。

```sh
python3 library.py borrow --record-id 书目编号一 --record-id 书目编号二
python3 library.py borrow --record-id 书目编号一 --record-id 书目编号二 --submit
```

`--submit` 会真实预借。只有需要寄送时才使用。部分成功时请查看 `confirmedBooks` 和官网失败原因。
