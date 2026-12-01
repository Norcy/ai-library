#!/bin/zsh
unsetopt xtrace

keychain="$HOME/Library/Keychains/MyAPIKey.keychain-db"
if [[ ! -f "$keychain" ]]; then
    print -u2 -- '找不到 MyAPIKey 钥匙串，请先用 my-api-key 初始化。'
    exit 1
fi
if [[ ! -t 0 ]]; then
    print -u2 -- '请在本机终端运行此命令，凭据需要隐藏输入。'
    exit 1
fi

for name in AI_LIBRARY_ACCOUNT AI_LIBRARY_PASSWORD; do
    if [[ "$name" == AI_LIBRARY_ACCOUNT ]]; then
        label=读者证号
        legacy=NSLIB_READER_ID
    else
        label=密码
        legacy=NSLIB_PASSWORD
    fi
    # 旧版录入的条目仍然可用，升级后无需重新输入。
    if /usr/bin/security find-generic-password -a default -s "$name" "$keychain" >/dev/null 2>&1 ||
       /usr/bin/security find-generic-password -a default -s "$legacy" "$keychain" >/dev/null 2>&1; then
        print -- "$name 已配置，保留原值。"
        continue
    fi
    read -rs "value?请输入深圳图书馆${label}（输入时不显示）：" && [[ -n "$value" ]] || exit 1
    print
    # 通过标准输入交给 security，避免凭据进入命令行参数和终端输出。
    hex=$(printf '%s' "$value" | /usr/bin/od -An -v -tx1 | /usr/bin/tr -d '[:space:]')
    instruction="add-generic-password -a default -s $name -T /usr/bin/security -X $hex ${(qqq)keychain}"
    if (( ${#instruction} >= 4095 )); then
        print -u2 -- '输入超过钥匙串命令的长度限制。'
        exit 1
    fi
    print -r -- "$instruction" | /usr/bin/security -i >/dev/null 2>&1
    stored=$(/usr/bin/security find-generic-password -a default -s "$name" -w "$keychain" 2>/dev/null)
    if [[ "$stored" != "$value" ]]; then
        print -u2 -- "无法核对 $name，请确认 MyAPIKey 钥匙串已解锁。"
        exit 1
    fi
    unset value stored hex instruction
    print -- "$name 已保存并核对。"
done
