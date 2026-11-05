' FUJION: стек WSL без окна (01.10 вечер, Алексей: «окно стека не выводить, прятать»).
' wsl.exe остаётся жить скрытым (держатель fujion-holder) — пока он жив, WSL не гасит службы. Лог — /tmp/cup_stack.log в WSL.
CreateObject("WScript.Shell").Run "wsl.exe -d Ubuntu-24.04 -u phoenix -- bash -lc ""bash ~/fujion/cup/start.sh > /tmp/cup_stack.log 2>&1""", 0, False
