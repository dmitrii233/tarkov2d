"""Цены и проверка сделки на копии схрона."""
from copy import copy, deepcopy

import inventory

SELL_PERCENT = 55
NO_SPACE = "Нет места в схроне"
NO_MONEY = "Недостаточно рублей"


def unit_price(item, buying):
    if buying:
        return inventory.ITEM_DB[item["name"]][3]
    maximum = item.get("max_durability", 1)
    remaining = min(maximum, max(0, item.get("durability", maximum)))
    return max(1, item["value"] * SELL_PERCENT * remaining // (100 * maximum))


def prepare(profile, item, buying, quantity):
    """Вернуть изменённый профиль или причину отказа, не меняя оригинал."""
    if not 1 <= quantity <= inventory.MAX_STACK or item["name"] == "Рубли":
        return None, "Недоступная сделка"
    if buying and item["name"] == inventory.BOSS_TROPHY:
        return None, "Только в рейде"
    total = unit_price(item, buying) * quantity
    candidate = copy(profile)
    if buying:
        if total > profile.money:
            return None, NO_MONEY
        candidate.stash = deepcopy(profile.stash)
        for _ in range(quantity):
            if candidate.stash.add(item["name"]) is None:
                return None, NO_SPACE
        candidate.money -= total
    else:
        index = next((i for i, stored in enumerate(profile.stash.items)
                      if stored is item), None)
        if index is None or quantity > item["count"]:
            return None, "Предмет недоступен"
        candidate.stash = deepcopy(profile.stash)
        target = candidate.stash.items[index]
        target["count"] -= quantity
        if not target["count"]:
            candidate.stash.items.pop(index)
        candidate.money += total
    return candidate, ""


def commit(profile, item, buying, quantity):
    candidate, error = prepare(profile, item, buying, quantity)
    if error:
        return error
    if not candidate.save():
        return "Ошибка сохранения. Сделка отменена"
    profile.money = candidate.money
    profile.stash = candidate.stash
    return ""
