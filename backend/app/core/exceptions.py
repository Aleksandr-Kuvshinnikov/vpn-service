


class AppError(Exception):
    pass



class UserAlreadyExists(AppError):
    pass



class InvalidCredentials(AppError):
    pass


class InvalidToken(AppError):
    pass