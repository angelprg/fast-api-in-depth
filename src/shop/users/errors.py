from shop.errors import ConflictError


class EmailTakenError(ConflictError):
    def __init__(self) -> None:
        super().__init__("There is already an account with this email address.")
