"""Проверка горячих клавиш: не заняты ли они игрой или Windows.

block — комбинацию назначить нельзя (её перехватывает Windows).
warn  — можно, но сработает и игра тоже (или клавиша сработает, пока пишешь в чат).
"""
from i18n import tr

# Клавиши PoE 2 по умолчанию. Ключ: (модификаторы, vk)
NONE, CTRL, ALT, SHIFT = (), ("ctrl",), ("alt",), ("shift",)


def _k(ch):
    return ord(ch)


GAME = {
    (NONE, 0x20): "Перекат / закрыть окна",
    (NONE, 0x09): "Карта",
    (NONE, 0x0D): "Чат",
    (NONE, _k("Q")): "Умение",
    (NONE, _k("W")): "Движение / умение",
    (NONE, _k("E")): "Умение",
    (NONE, _k("R")): "Умение",
    (NONE, _k("T")): "Умение",
    (NONE, _k("A")): "Движение",
    (NONE, _k("S")): "Движение",
    (NONE, _k("D")): "Движение",
    (NONE, _k("1")): "Флакон 1",
    (NONE, _k("2")): "Флакон 2",
    (NONE, _k("6")): "Умение",
    (NONE, _k("7")): "Умение",
    (NONE, _k("X")): "Смена оружия",
    (NONE, _k("F")): "Подобрать предмет",
    (NONE, _k("Z")): "Подсветка предметов",
    (NONE, _k("O")): "Настройки",
    (NONE, _k("C")): "Персонаж",
    (NONE, _k("J")): "Друзья и гильдия",
    (NONE, _k("L")): "Рейтинг",
    (NONE, _k("I")): "Инвентарь",
    (NONE, _k("H")): "Испытания",
    (NONE, _k("K")): "Косметика",
    (NONE, _k("N")): "Купленные предметы",
    (NONE, _k("B")): "События",
    (NONE, _k("U")): "Задания",
    (NONE, _k("P")): "Дерево пассивных умений",
    (NONE, _k("M")): "Магазин",
    (NONE, _k("V")): "Окно лиги",
    (NONE, _k("G")): "Умения",
    (NONE, 0xDE): "Миньоны / окно лиги",
    (NONE, 0xBA): "Помощь",
    (NONE, 0x77): "Скриншот",
    (NONE, 0x70): "Статистика производительности",
    (NONE, 0x21): "Приблизить камеру",
    (NONE, 0x22): "Отдалить камеру",
    (CTRL, _k("Q")): "Умение",
    (CTRL, _k("W")): "Умение",
    (CTRL, _k("E")): "Умение",
    (CTRL, _k("R")): "Умение",
    (CTRL, _k("T")): "Умение",
    (CTRL, _k("U")): "Атлас",
    (CTRL, _k("C")): "Скопировать предмет",
    (CTRL, _k("F")): "Поиск в тайнике",
    (CTRL, 0x0D): "Ответить в чате",
    (("alt", "ctrl"), _k("C")): "Подробно скопировать предмет",
    (ALT, 0x0D): "Полный экран / окно",
    (ALT, 0xBF): "Торговля",
}

# Перехватывает Windows — до программы не дойдёт или сломает игру
SYSTEM = {
    (ALT, 0x09): "Переключение окон (Alt + Tab)",
    (ALT, 0x73): "Закрытие окна (Alt + F4)",
    (ALT, 0x1B): "Переключение окон (Alt + Esc)",
    (CTRL, 0x1B): "Меню Пуск",
    (("ctrl", "shift"), 0x1B): "Диспетчер задач",
    (("alt", "ctrl"), 0x2E): "Ctrl + Alt + Del",
    (ALT, 0x20): "Системное меню окна",
    (NONE, 0x2C): "Print Screen",
}

PLAIN_OK = {0x1B} | set(range(0x70, 0x88))   # Esc и F1–F24 без модификаторов — нормально


# Популярные прайсчекеры (Awakened PoE Trade / Exiled Exchange 2) — их клавиши по умолчанию
TOOLS = {
    (("ctrl",), _k("D")): "Exiled Exchange / Awakened: проверка цены",
    (("alt",), _k("D")): "Exiled Exchange / Awakened: проверка предмета",
    (("alt",), _k("W")): "Exiled Exchange / Awakened: открыть вики",
    (("ctrl", "shift"), _k("D")): "Exiled Exchange: прайсчек",
}


def check(binding):
    """Возвращает (уровень, текст): уровень 'block', 'warn' или None."""
    if not binding:
        return None, ""
    key = (tuple(sorted(binding.get("mods", []))), binding.get("vk"))
    if key in SYSTEM:
        return "block", tr("Эту комбинацию перехватывает Windows: {w}").format(w=tr(SYSTEM[key]))
    if key in GAME:
        return "warn", tr("В игре это «{a}» — игра тоже сработает").format(a=tr(GAME[key]))
    if key in TOOLS:
        return "warn", tr("Это клавиша другой программы — {a}").format(a=tr(TOOLS[key]))
    if not key[0] and key[1] not in PLAIN_OK:
        return "warn", tr("Клавиша без Alt / Ctrl сработает, даже когда пишешь в чат")
    return None, ""
