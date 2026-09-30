


class AppError(Exception):
    pass



class UserAlready(AppError):
    pass



class InvalidCredentials(AppError):
    pass


class InvalidToken(AppError):
    pass