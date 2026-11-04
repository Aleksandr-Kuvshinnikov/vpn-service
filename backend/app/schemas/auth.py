"""Pydantic-схемы входа по почте и работы с токенами (API приложения)."""

from pydantic import BaseModel, EmailStr, Field


class EmailCodeRequest(BaseModel):
    """Запрос кода входа.

    Attributes:
        email: Адрес, на который отправить код.
    """

    email: EmailStr = Field(max_length=254)


class EmailCodeVerify(BaseModel):
    """Проверка кода входа.

    Attributes:
        email: Адрес, на который был отправлен код.
        code: Шестизначный код из письма.
    """

    email: EmailStr = Field(max_length=254)
    code: str = Field(pattern=r"^\d{6}$")


class OkResponse(BaseModel):
    """Одинаковый ответ на запрос кода: не раскрывает, есть ли у адреса аккаунт."""

    ok: bool = True


class RefreshRequest(BaseModel):
    """Тело запросов refresh и logout.

    Attributes:
        refresh_token: Refresh-токен, выданный при входе или прошлом обновлении.
    """

    refresh_token: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    """Пара токенов для приложения.

    Приложение хранит refresh-токен само (Keychain / Keystore): cookie у нативного
    клиента не используются.

    Attributes:
        access_token: Короткоживущий JWT для заголовка Authorization.
        refresh_token: Непрозрачный refresh-токен; при обновлении заменяется новым.
        token_type: Всегда «bearer».
        expires_in: Через сколько секунд истекает access-токен.
    """

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
