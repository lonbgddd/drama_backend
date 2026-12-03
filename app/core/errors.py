class AppError(Exception):
    """Business error rendered as the standard envelope."""

    def __init__(self, code: int, message: str, *, http_status: int | None = None, data=None):
        self.code = code
        self.message = message
        self.http_status = http_status or (code if 400 <= code < 600 else 400)
        self.data = data


def bad_request(msg: str, data=None):
    return AppError(400, msg, data=data)


def unauthorized(msg: str = "Unauthorized"):
    return AppError(401, msg)


def forbidden(msg: str = "Forbidden", data=None):
    return AppError(403, msg, data=data)


def not_found(msg: str = "Not found"):
    return AppError(404, msg)


def conflict(msg: str, data=None):
    return AppError(409, msg, data=data)


def too_many(msg: str, data=None):
    return AppError(429, msg, data=data)


def insufficient_points(needed: int, balance: int):
    # 402 is the conventional "payment required" status; clients map it to "go earn points".
    return AppError(402, "Not enough points", data={"needed": needed, "balance": balance})
