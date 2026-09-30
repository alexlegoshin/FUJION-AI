"""Генератор картинки для g2 (запускать conda-Python на Windows: там есть PIL и шрифты). Таблица — ROWS ниже, её же проверяет hidden_test."""
from PIL import Image, ImageDraw, ImageFont
import os

ROWS = [["Город", "Январь, °C", "Июль, °C", "Осадки, мм"],
        ["Москва", "-6.5", "19.2", "707"],
        ["Казань", "-10.4", "20.2", "578"],
        ["Сочи", "6.1", "23.6", "1703"],
        ["Мурманск", "-10.1", "13.1", "513"],
        ["Иркутск", "-17.8", "18.4", "478"],
        ["Калининград", "-0.7", "18.1", "838"]]
font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 26)
bold = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 26)
W = [230, 190, 170, 200]; RH = 52; PAD = 14
img = Image.new("RGB", (sum(W) + 2, RH * len(ROWS) + 2), "white"); d = ImageDraw.Draw(img)
for r, row in enumerate(ROWS):
    y = r * RH
    if r == 0:
        d.rectangle([0, 0, sum(W), RH], fill=(225, 232, 240))
    x = 0
    for c, cell in enumerate(row):
        d.rectangle([x, y, x + W[c], y + RH], outline=(120, 120, 120))
        d.text((x + PAD, y + 12), cell, fill="black", font=bold if r == 0 else font)
        x += W[c]
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed", "table.png")
os.makedirs(os.path.dirname(out), exist_ok=True); img.save(out); print(out, img.size)
