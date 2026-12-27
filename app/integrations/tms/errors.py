class TMSError(Exception):
    """Base class for TMS integration errors."""

class TMSHTTPError(TMSError):
    def __init__(self,status_code:int,method:str,path:str):
        self.status_code=status_code
        self.method=method
        self.path=path

        super().__init__(
            f"TMS returned HTTP {status_code}"
            f"for {method} {path}"
        )
class TMSConnectionError(TMSError):
    """Network or connection failure."""

class TMSResponseError(TMSError):
    """Unexpected or invalid response format."""
