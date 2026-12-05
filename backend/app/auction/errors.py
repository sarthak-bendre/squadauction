class GameError(Exception):
    def __init__(self, code: str, message: str, status: int = 409, **details) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, **self.details}


def not_found(what: str = "Room") -> GameError:
    return GameError("not_found", f"{what} not found", status=404)


def forbidden(message: str = "You are not a member of this room") -> GameError:
    return GameError("forbidden", message, status=403)
