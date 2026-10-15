"""Pydantic-схемы запросов и ответов аутентификации."""

import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    """Тело запроса регистрации.

    Attributes:
        password: Пароль длиной 8–128 символов; верхняя граница защищает
            от перегрузки хешера слишком длинными строками.
    """

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Тело запроса входа.

    Длина пароля не проверяется: ограничения регистрации не должны
    раскрываться при входе.
    """

    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """Ответ с access-токеном; refresh-токен передаётся отдельно, в cookie."""

    access_token: str
    token_type: str = "bearer"


class UserRead(BaseModel):
    """Публичное представление пользователя; чувствительные поля не включены."""

    id: int
    email: str
    is_active: bool
    created_at: datetime.datetime
    model_config = ConfigDict(from_attributes=True)
