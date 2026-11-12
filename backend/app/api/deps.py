"""FastAPI-зависимости: сервисы, текущий пользователь и клиент Remnawave."""

import hmac
import logging

from fastapi import Depends, Header, HTTPException, status
from fastapi.requests import Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import InvalidToken
from app.core.security import decode_access_token
from app.db.session import get_session
from app.integrations.email.base import EmailSender
from app.integrations.email.console import ConsoleEmailSender
from app.integrations.email.postbox import PostboxEmailSender
from app.integrations.email.smtp import SmtpEmailSender
from app.integrations.email.unisender import UnisenderGoEmailSender
from app.integrations.payments.base import PaymentMethod, PaymentProvider
from app.integrations.payments.fake import FakeProvider
from app.integrations.payments.freekassa import FreeKassaProvider
from app.integrations.payments.rollypay import RollyPayProvider
from app.integrations.remnawave.client import RemnawaveClient
from app.integrations.telegram.client import TelegramClient
from app.models.user import User
from app.repositories.user import UserRepository
from app.services.auth import AuthService
from app.services.email_auth import EmailAuthService
from app.services.payment import PaymentService
from app.services.subscription import SubscriptionService

logger = logging.getLogger(__name__)

bearer = HTTPBearer(auto_error=False)


async def get_auth_service(session: AsyncSession = Depends(get_session)) -> AuthService:
    """Создаёт `AuthService` на сессии текущего запроса."""
    return AuthService(session)


async def get_user_repository(session: AsyncSession = Depends(get_session)) -> UserRepository:
    """Создаёт `UserRepository` на сессии текущего запроса (для сводок без сервиса)."""
    return UserRepository(session)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
) -> User:
    """Определяет текущего пользователя по access-токену из заголовка Authorization.

    `HTTPBearer` создан с `auto_error=False`, чтобы отсутствие заголовка давало
    тот же `InvalidToken` (401 с `WWW-Authenticate`), что и невалидный токен.
    Заблокированный пользователь отклоняется так же, как несуществующий.

    Args:
        credentials: Bearer-учётные данные из заголовка, если он передан.
        session: Сессия БД текущего запроса.

    Returns:
        Активный пользователь, которому принадлежит токен.

    Raises:
        InvalidToken: Заголовка нет, токен невалиден/просрочен, пользователь
            не найден или деактивирован.
    """
    if credentials is None:
        raise InvalidToken()

    user_id = decode_access_token(credentials.credentials)

    user = await UserRepository(session).get_by_id(user_id)

    if user is None or not user.is_active:
        raise InvalidToken()

    return user


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
) -> User | None:
    """Как `get_current_user`, но без токена возвращает None вместо ошибки.

    Нужен публичным эндпоинтам, которые отвечают по-разному для гостя и для пользователя
    (например, `GET /plans`). Невалидный токен всё равно отклоняется: молча превращать
    его в «гостя» значило бы скрывать от приложения, что сессия закончилась.

    Args:
        credentials: Bearer-учётные данные из заголовка, если он передан.
        session: Сессия БД текущего запроса.

    Returns:
        Активный пользователь или None, если заголовка нет.

    Raises:
        InvalidToken: Токен передан, но невалиден, или пользователь не найден/деактивирован.
    """
    if credentials is None:
        return None
    return await get_current_user(credentials, session)


def log_client_version(
    request: Request, x_client: str | None = Header(default=None, alias="X-Client")
) -> None:
    """Пишет в лог версию клиента из заголовка `X-Client` (например, `climb-app/0.1`).

    Пока только наблюдение: запросы без заголовка не отклоняются (так можно проверять API
    через curl). Позже здесь можно отвечать 426 на устаревшие версии.

    Args:
        request: Текущий запрос (для пути).
        x_client: Значение заголовка; обрезается, чтобы не раздувать лог.
    """
    logger.info("app client=%s path=%s", (x_client or "-")[:64], request.url.path)


def get_client_ip(request: Request) -> str:
    """Возвращает IP клиента для лимитов.

    Uvicorn запущен с `--proxy-headers`, поэтому `request.client` уже содержит адрес
    из `X-Forwarded-For` от Caddy (порт бэкенда снаружи недоступен).

    Args:
        request: Текущий запрос.

    Returns:
        IP клиента или «unknown», если определить не удалось.
    """
    return request.client.host if request.client else "unknown"


def build_email_sender() -> EmailSender | None:
    """Создаёт отправитель писем по настройке `email_sender`.

    Консольный отправитель печатает код в лог, поэтому разрешён только в dev-окружении.

    Returns:
        Отправитель или None, если отправка не настроена (вход по почте тогда отвечает 503).
    """
    if settings.email_sender == "console" and settings.app_env == "dev":
        return ConsoleEmailSender()
    if settings.email_sender == "unisender":
        if not settings.unisender_api_key or not settings.unisender_from_email:
            return None
        return UnisenderGoEmailSender(
            api_key=settings.unisender_api_key,
            from_email=settings.unisender_from_email,
            from_name=settings.unisender_from_name,
            base_url=settings.unisender_base_url,
            timeout=settings.unisender_timeout,
        )
    if settings.email_sender == "postbox":
        if not settings.postbox_access_key_id or not settings.postbox_secret_access_key:
            return None
        return PostboxEmailSender(
            access_key_id=settings.postbox_access_key_id,
            secret_access_key=settings.postbox_secret_access_key,
            from_email=settings.postbox_from_email,
            from_name=settings.postbox_from_name,
            endpoint=settings.postbox_endpoint,
            timeout=settings.postbox_timeout,
        )
    if settings.email_sender == "smtp":
        if not settings.smtp_host or not settings.smtp_from:
            return None
        return SmtpEmailSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            user=settings.smtp_user,
            password=settings.smtp_password,
            sender=settings.smtp_from,
            security=settings.smtp_security,
            timeout=settings.smtp_timeout,
        )
    return None


async def get_email_auth_service(
    session: AsyncSession = Depends(get_session),
) -> EmailAuthService:
    """Создаёт `EmailAuthService` на сессии запроса с настроенным отправителем."""
    return EmailAuthService(session, build_email_sender())


def require_app_payments_enabled(user: User = Depends(get_current_user)) -> None:
    """Пропускает запрос, только если оплата доступна этому пользователю приложения.

    Как `require_payments_enabled`, но проверка идёт по почте (`app_payments_only_for`).

    Args:
        user: Текущий пользователь.

    Raises:
        HTTPException: 503, если оплата выключена или недоступна этому пользователю.
    """
    if not settings.app_payments_allowed_for(user.email):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Payments are disabled"
        )


def get_remnawave_client(request: Request) -> RemnawaveClient:
    """Создаёт `RemnawaveClient` поверх общего HTTP-клиента из `app.state`.

    HTTP-клиент один на приложение (создаётся в lifespan), а сам
    `RemnawaveClient` лёгкий и создаётся на каждый запрос.
    """
    return RemnawaveClient(request.app.state.remnawave_http)


def get_subscription_service(
    session: AsyncSession = Depends(get_session),
    remnawave: RemnawaveClient = Depends(get_remnawave_client),
) -> SubscriptionService:
    """Собирает `SubscriptionService` из сессии запроса, клиента Remnawave и настроек."""
    return SubscriptionService(session, remnawave, settings)


def verify_service_token(
    x_service: str | None = Header(default=None, alias="X-Service-Token"),
) -> None:
    """Проверяет служебный токен бота из заголовка X-Service-Token.

    Защищает internal-эндпоинты: их вызывает только бот, у которого есть этот токен.
    Сравнение идёт по байтам и за постоянное время (`hmac.compare_digest`), чтобы
    по скорости ответа нельзя было подобрать токен. Байты нужны потому, что
    `compare_digest` на строках с не-ASCII символами бросает TypeError (был бы 500).

    Raises:
        HTTPException: 401, если заголовка нет или токен не совпал.
    """
    if x_service is None or not hmac.compare_digest(
        x_service.encode(), settings.internal_api_token.encode()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid service token"
        )


async def get_telegram_user(
    tg_id: int, auth_service: AuthService = Depends(get_auth_service)
) -> User:
    return await auth_service.get_or_create_by_telegram(tg_id)


def build_provider(name: str) -> PaymentProvider | None:
    """Создаёт платёжку по имени.

    Единственное место, где имя превращается в класс: чтобы подключить настоящую
    платёжку, добавьте здесь ветку с её классом. Неизвестное имя даёт None, а не
    исключение: имя приходит и из настроек, и из адреса вебхука (его вводит кто угодно),
    поэтому решение, что делать с неизвестной платёжкой, принимает вызывающий:
    создание платежа падает с RuntimeError, вебхук отвечает 404.

    Платёжка с ключами берётся только если они заданы: RollyPay без секрета подписи
    проверял бы подпись пустым ключом, поэтому без ключей он считается неподключённым
    (None: вебхук отвечает 404, создание платежа падает с RuntimeError).

    Args:
        name: Имя платёжки: "fake", "rollypay" или "freekassa".

    Returns:
        Платёжка или None, если такого имени нет или она не настроена.
    """
    if name == "fake":
        return FakeProvider()
    if name == "rollypay":
        if not settings.rollypay_api_key or not settings.rollypay_signing_secret:
            return None
        return RollyPayProvider(
            api_key=settings.rollypay_api_key,
            signing_secret=settings.rollypay_signing_secret,
            base_url=settings.rollypay_base_url,
            test=settings.rollypay_test,
        )
    if name == "freekassa":
        if not (
            settings.freekassa_merchant_id
            and settings.freekassa_api_key
            and settings.freekassa_secret2
        ):
            return None
        return FreeKassaProvider(
            merchant_id=settings.freekassa_merchant_id,
            api_key=settings.freekassa_api_key,
            secret2=settings.freekassa_secret2,
            api_url=settings.freekassa_api_url,
            allowed_ips=tuple(
                ip.strip() for ip in settings.freekassa_allowed_ips.split(",") if ip.strip()
            ),
            fallback_ip=settings.freekassa_bot_ip,
        )
    return None


def available_payment_methods() -> list[PaymentMethod]:
    """Способы оплаты, из которых пользователь выбирает в боте и приложении.

    Выбор есть только у FreeKassa (СБП первым, затем карта). У остальных платёжек список пуст,
    и клиент сразу создаёт платёж без выбора.
    """
    if settings.payment_provider == "freekassa":
        return [PaymentMethod.SBP, PaymentMethod.CARD]
    return []


def get_payment_provider() -> PaymentProvider:
    """Платёжка из настройки `payment_provider` — для создания новых платежей.

    Raises:
        RuntimeError: В настройке указана неизвестная платёжка.
    """
    provider = build_provider(settings.payment_provider)
    if provider is None:
        raise RuntimeError(f"Unknown payment provider: {settings.payment_provider}")
    return provider


def get_webhook_provider(provider: str) -> PaymentProvider:
    """Платёжка из адреса вебхука `/payments/webhook/{provider}`.

    Вебхук разбирает та платёжка, которая его прислала, а не та, что сейчас выбрана
    в настройке: так оплаты, начатые через прежнюю платёжку, не теряются после смены.

    Args:
        provider: Имя платёжки из пути запроса.

    Raises:
        HTTPException: 404, если такой платёжки нет.
    """
    built = build_provider(provider)
    if built is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown provider")
    return built


def require_payments_enabled(tg_id: int) -> None:
    """Пропускает запрос, только если оплата доступна этому пользователю.

    Оплата включается настройкой `payments_enabled`, а на время проверки её можно
    ограничить списком `payments_only_for` (см. `Settings.payments_allowed_for`).
    `tg_id` берётся из пути эндпоинта `/{tg_id}/payments`.

    Подключается к эндпоинту создания платежа через `dependencies=[...]`: такие
    зависимости считаются раньше остальных, поэтому при выключенной оплате ответ 503
    приходит до выбора платёжки и обращения к БД. На вебхуки флаг не влияет.

    Args:
        tg_id: Telegram ID пользователя из пути запроса.

    Raises:
        HTTPException: 503, если оплата выключена или недоступна этому пользователю.
    """
    if not settings.payments_allowed_for(tg_id):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Payments are disabled"
        )


def get_payment_service(
    session: AsyncSession = Depends(get_session),
    provider: PaymentProvider = Depends(get_payment_provider),
    subscriptions: SubscriptionService = Depends(get_subscription_service),
) -> PaymentService:
    """Собирает `PaymentService` из сессии запроса, платёжки и сервиса подписок."""
    return PaymentService(session, provider, subscriptions)


def get_webhook_payment_service(
    provider: PaymentProvider = Depends(get_webhook_provider),
    session: AsyncSession = Depends(get_session),
    subscriptions: SubscriptionService = Depends(get_subscription_service),
) -> PaymentService:
    """Собирает `PaymentService` для вебхука с платёжкой из пути запроса.

    `provider` стоит первым: зависимости считаются по порядку, и для неизвестного
    имени 404 возвращается до того, как создаются сессия БД и сервис подписок.
    """
    return PaymentService(session, provider, subscriptions)


def get_telegram_client(request: Request) -> TelegramClient:
    """Создаёт `TelegramClient` поверх общего HTTP-клиента из `app.state`.

    HTTP-клиент один на приложение (создаётся в lifespan), сам `TelegramClient`
    лёгкий и создаётся на каждый запрос.
    """
    return TelegramClient(request.app.state.telegram_http)
