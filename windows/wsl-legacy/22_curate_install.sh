#!/bin/bash
# Порядок в wsl/install: только настоящие шаги, по порядку; пробы и отладка -> ~/archive. Запуск от phoenix.
set -u
I=~/fujion/wsl/install; A=~/archive/2026-09-30/install-probes; mkdir -p $A; cd $I
declare -A NEW=(
  [01_base.sh]=01_base_packages.sh
  [02_cuda.sh]=02_cuda_12.9.sh
  [03_llamacpp.sh]=03_llama_cpp_build.sh
  [10_models_mount.sh]=04_models_disk_mount.sh
  [12_models_up_fix.sh]=05_models_up.sh
  [08_relief.sh]=06_guard_relief_service.sh
  [13_llamaswap.sh]=07_llama_swap.sh
  [07_opencode.sh]=08_agent_opencode_build.sh
  [16b_hermes_sync.sh]=09_agent_hermes.sh
  [04_omnicoder.sh]=11_download_omnicoder.sh
  [14_gen_download.sh]=12_download_generalist.sh
  [18_llm_download.sh]=13_download_monster_uncensored.sh
  [19_media_download.sh]=14_download_image_video_voice.sh
)
for f in *.sh; do
  if [ -n "${NEW[$f]:-}" ]; then mv "$f" "${NEW[$f]}"; echo "  шаг: $f -> ${NEW[$f]}"; else mv "$f" $A/; echo "  в архив: $f"; fi
done
# агенты с официальными установщиками — один шаг, как делали 30.09
cat > 10_agents_official.sh <<'EOF'
#!/bin/bash
# Агенты, которые ставятся официальными сборками (исходники самих программ в зеркалах либо не публикуются, либо сборка долгая).
set -e
export PATH=~/.local/bin:$PATH
# claude-code (Anthropic): ~/.local/bin/claude
command -v claude >/dev/null || curl -fsSL https://claude.ai/install.sh | bash
# kimi-code (Moonshot): ~/.kimi-code/bin/kimi
[ -x ~/.kimi-code/bin/kimi ] || curl -fsSL https://code.kimi.com/kimi-code/install.sh | bash
# prime-agent (Prime Intellect): официальный установщик виснет на загрузке Node -> ставим архив руками, сверка по SHA256SUMS
V=0.9.8; F=prime-agent-$V-linux-x64-baseline.tar.gz; U=https://pub-728493de92a943e2a9b2d17b4719f318.r2.dev/releases/v$V
if [ ! -x ~/.prime/agent/app/prime-agent ]; then
  cd /tmp && curl -fsSLO $U/$F && curl -fsSL -o SHA256SUMS.prime $U/SHA256SUMS && grep " $F" SHA256SUMS.prime | sha256sum -c -
  mkdir -p ~/.prime/agent/app && tar xzf /tmp/$F -C ~/.prime/agent/app && ln -sf ~/.prime/agent/app/prime-agent ~/.local/bin/prime-agent
fi
claude --version; ~/.kimi-code/bin/kimi --version; prime-agent --version
EOF
chmod +x *.sh
cat > README.md <<'EOF'
# Установка стека в WSL — по порядку

| Шаг | Что | Кем |
|---|---|---|
| 01 | базовые пакеты (сборка, cmake, git, python, nvtop) | root |
| 02 | CUDA 12.9 минимум (sm_61 есть; 13 без Pascal) | root |
| 03 | llama.cpp под TITAN (sm_61, без AVX2) -> `~/engines/llama.cpp` | phoenix |
| 04 | диск моделей D: по метке `fujion-models` -> `/mnt/models` (fstab, sudo на mount) | root |
| 05 | `models-up` — подключить диск (задача Windows `\FUJION\Mount models`, без UAC) | root |
| 06 | служба `fujion-relief` — сторож Windows гасит модели при аварии | root |
| 07 | llama-swap v260, служба на 127.0.0.1:8080, конфиг `~/fujion/models/llama-swap.yaml` | root |
| 08 | opencode из `agents/opencode` (Bun, baseline, `OPENCODE_VERSION`) | phoenix |
| 09 | hermes-agent из `agents/hermes-agent` (`uv sync --frozen`) | phoenix |
| 10 | claude-code, kimi-code, prime-agent — официальные сборки | phoenix |
| 11–14 | загрузка моделей со сверкой SHA256 (OmniCoder, генералист, монстр и без цензуры, картинки/видео/голос) | phoenix |

Windows-часть (задачи, сторож, диск D:) — `E:\Documents\Claude Code\_outside\*.cmd`.
EOF
ls $I
