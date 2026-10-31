class InvalidWebhook(Exception):
    """Вебхук не прошёл проверку: битый JSON, нет полей, неверная подпись."""


class PaymentProviderError(Exception):
    """Платёжка не смогла создать платёж: сеть, таймаут, ответ не 2xx или неожиданный формат."""
