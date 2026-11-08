@chcp 65001 >nul
@echo off
rem DigUp (llama.cpp/Vulkan) - only TITAN X. Without it the model is split across TITAN X + GTX 960.
setx GGML_VK_VISIBLE_DEVICES 0
echo Готово. Подействует после выхода и входа в Windows (или перезапуска DigUp из свежего проводника).
pause
