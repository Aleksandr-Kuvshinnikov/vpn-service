from fastapi import Request, status, FastAPI
from fastapi.responses import JSONResponse
from app.core.exceptions import UserAlreadyExists, InvalidCredentials, InvalidToken





async def user_already_exists_handler(request: Request, exc: UserAlreadyExists) -> JSONResponse:

    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail" : "User already exists"},
    )


async def invalid_credentials_handler(request: Request, exc: InvalidCredentials) -> JSONResponse:

    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail" : "Invalid password or email"},
    )

async def invalid_token_handler(request: Request, exc: InvalidToken) -> JSONResponse:

    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail" : "Invalid or expired token"},
        headers={"WWW-Authenticate": "Bearer"}
    )



def register_exceptions_handlers(app: FastAPI) -> None:
    app.add_exception_handler(UserAlreadyExists, user_already_exists_handler)
    app.add_exception_handler(InvalidCredentials, invalid_credentials_handler)
    app.add_exception_handler(InvalidToken, invalid_token_handler)


