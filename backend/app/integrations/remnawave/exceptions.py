class RemnawaveError(Exception):
    pass


class RemnawaveUnavailable(RemnawaveError):  # таймаут, нет связи, 5xx
    pass


class RemnawaveAuthError(RemnawaveError):  # 401/403 — неверный токен
    pass


class RemnawaveNotFound(RemnawaveError):  # 404
    pass


class RemnawaveConflict(RemnawaveError):  # username уже существует (A019)
    pass
