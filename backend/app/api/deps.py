"""FastAPI-зависимости: сервисы, текущий пользователь и клиент Remnawave."""

import hmac

from fastapi import Depends, Header, HTTPException, status
from fastapi.requests import Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import InvalidToken
from app.core.security import decode_access_token
from app.db.session import get_session
from app.integrations.payments.base import PaymentProvider
from app.integrations.payments.fake import FakeProvider
from app.integrations.payments.rollypay import RollyPayProvider
from app.integrations.remnawave.client import RemnawaveClient
from app.integrations.telegram.client import TelegramClient
from app.models.user import User
from app.repositories.user import UserRepository
from app.services.auth import AuthService
from app.services.payment import PaymentService
from app.services.subscription import SubscriptionService

bearer = HTTPBearer(auto_error=False)


async def get_auth_service(session: AsyncSession = Depends(get_session)) -> AuthService:
    """Создаёт `AuthService` на сессии текущего запроса."""
    return AuthService(session)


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
        name: Имя платёжки, например "fake" или "rollypay".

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
    return None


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
