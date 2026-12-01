# Рекламний ролик Doctrina (робочі матеріали)

- `ui/` — екрани додатка (HTML → PNG 1170×2532, `node render.js`), логотип. Стан екрана керується через `window.setScene({...})`.
- `blender/` — процедурна сцена на Blender 5.3 як модулі Python: кімната (`env.py`), телефон (`phone.py`), герой (`human.py`, `hero.py`, `grip.py`), кадри (`shots.py`).
- `preview/` — пробні кадри.

Запуск: `python3 -m venv bl && bl/bin/pip install bpy==5.3.0`, далі `bl/bin/python -I blender/shots.py ots 0.5 48`.
Тіло героя будується з відкритих даних MakeHuman (CC0): `git clone --depth 1 https://github.com/makehumancommunity/mpfb2`, шлях до `src/mpfb/data` — у змінній `MH_DATA`.
