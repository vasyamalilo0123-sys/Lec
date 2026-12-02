# Промо Doctrina — «Пульс знань»

Ролик на 60 с, 9:16 (1080×1920), 30 кадрів/с. Уся сцена процедурна, у Blender 5.3 (`bpy`), рушій Cycles на процесорі. Звук синтезовано кодом.

## Сюжет

| Час | Розділ | Що в кадрі |
|---|---|---|
| 0–6 с | Гачок | ЕКГ б'ється в темряві: «До Кроку — 7 днів», «а в голові — хаос» |
| 6–14 с | Хаос | останній удар серця вибухає вихором із 420 карток; лічильник «90 000+ питань», «490 буклетів», «Як це все вивчити?» |
| 14–20 с | Порядок | картки злітаються в орбіти довкола знака (коло з пульсом), позаду стіна буклетів; «Doctrina — тести Крок з поясненнями» |
| 20–26 с | Буклети | Крок 1·2·3·М·Б падають і розкладаються на сторінки |
| 26–32 с | Пояснення | картка-питання перевертається: правильна відповідь і розбір |
| 32–38 с | Інтервальне повторення | крива забування без повторень і з повтореннями |
| 38–44 с | Режим іспиту | таймер і сітка відповідей |
| 44–60 с | Фінал | пульс піднімається вгору: «Не зубри. Розумій. Пам'ятай.», знак, doctrina.space |

## Факти (перевірено 2 грудня 2026 року на doctrina.space)

- Буклети Крок 1, 2, 3, М, Б, пояснення, інтервальне повторення, режим іспиту — сторінки [про платформу](https://doctrina.space/about) і [головна](https://doctrina.space/).
- На різних сторінках сайту обсяг указано по-різному: 489–492 буклети, 91 230–91 680 питань. У ролику стоять округлені «490 буклетів» і «90 000+ питань».
- Фірмових кольорів і логотипа з сайту отримати не вдалося. Палітра (м'ятна, фіолетова, коралова) і знак «коло з пульсом» — власні. Перед публікацією їх варто звірити з брендом.

## Як зібрати

```bash
pip install bpy==5.3.0                     # Blender як модуль Python
python3 scene.py --stills 3 17 55          # перевірочні кадри (PROMO_PCT=40 для швидкості)
PROMO_PCT=67 PROMO_OUT=frames python3 scene.py --render 1 1800   # ~6 с/кадр на 4 ядрах
python3 audio.py                           # soundtrack.wav за cues.json
ffmpeg -framerate 30 -i frames/f_%04d.png -i soundtrack.wav \
  -vf "scale=1080:1920:flags=lanczos,unsharp=5:5:0.4,fade=t=out:st=59.5:d=0.5" \
  -af loudnorm=I=-14:TP=-1 -c:v libx264 -crf 17 -pix_fmt yuv420p -c:a aac -b:a 192k doctrina_promo.mp4
```

Змінні середовища: `PROMO_PCT` (відсоток роздільності), `PROMO_SPP` (семпли, типово 14), `PROMO_OUT` (тека кадрів), `PROMO_COMP=0` (вимкнути компоузинг).

## Дизайн і рух (версія 2)

- Скіли дизайну: `impeccable` ([pbakaus/impeccable](https://github.com/pbakaus/impeccable)), `taste-skill` ([Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill)), `apple-design` ([dickwu/apple-design-skill](https://github.com/dickwu/apple-design-skill)).
  - Без «надзаголовка» над заголовком і без шаблону «велике число + дрібні підписи».
  - Без фіолетового: один м'ятний акцент і кораловий колір для помилок.
  - Режим іспиту показано інтерфейсом застосунку в рамці телефона, а не декоративним кільцем.
  - Шрифт Geologica замість системного; трекінг залежить від кегля.
- Скіли руху: `emil-design-eng`, `choreograph`, `review-animations`, `animation-vocabulary` ([emilkowalski/skills](https://github.com/emilkowalski/skills)), `motion-design` ([lottiefiles/motion-design-skill](https://github.com/lottiefiles/motion-design-skill)).
  - Криві `cubic-bezier(0.23,1,0.32,1)` для появ і `(0.77,0,0.175,1)` для прольотів камери.
  - Заголовки з'являються хвилею по словах із затримками, що скорочуються, від масштабу 0,94 разом із прозорістю.
  - Виходи разом і швидші за появи.
  - Підписи прив'язані до моменту, коли головний елемент «приземляється»: удар серця, перевертання картки, падіння буклета.
  - На переходах — motion blur.

## Використані Blender-скіли

Скіли спільноти встановлено в `~/.claude/skills`:
- `animation-direction` ([DisturbedMediaGroup/claude-animation-skill](https://github.com/DisturbedMediaGroup/claude-animation-skill)): `anim_lib` з ease/overshoot/stagger, структура битів, розміри в кадрі. Для Blender 5 `get_fcurve` замінено на channelbag API.
- `blender-pro-workflow`, `blender-cameras`, `blender-lighting`, `blender-materials`, `blender-rendering`, `orbital-hud-motion`, `animation-quality-gate` ([RobLe3/cc-blender-skill](https://github.com/RobLe3/cc-blender-skill)).
- `blender-compositing-nodes`, `blender-python-scripting` ([ra100/blender-claude-plugin](https://github.com/ra100/blender-claude-plugin)): світіння через Glare і компоузер на CPU.
