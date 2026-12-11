class Rejection(Exception):
    def __init__(self, status, code, **facts):
        super().__init__(code)
        self.status = status
        self.code = code
        self.facts = facts


class ReplicaMismatch(RuntimeError):
    pass
