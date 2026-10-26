class InvalidWebhook(Exception):
    """Вебхук не прошёл проверку: битый JSON, нет полей, неверная подпись."""
