"""Исключения интеграции с Remnawave."""


class RemnawaveError(Exception):
    """Базовая ошибка взаимодействия с панелью Remnawave."""


class RemnawaveUnavailable(RemnawaveError):  # таймаут, нет связи, 5xx
    """Панель недоступна: таймаут, сетевая ошибка или ответ 5xx."""


class RemnawaveAuthError(RemnawaveError):  # 401/403 — неверный токен
    """Панель отклонила токен (401/403)."""


class RemnawaveNotFound(RemnawaveError):  # 404
    """Запрошенный объект не найден в панели (404)."""


class RemnawaveConflict(RemnawaveError):  # username уже существует (A019)
    """Пользователь с таким username уже существует в панели (errorCode A019)."""
