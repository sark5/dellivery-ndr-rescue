
from pydantic import BaseModel, Field, SecretStr


class EvalStartRequest(BaseModel):

    awb: str = Field(
        min_length=1,
        max_length=100
    )

    tms_api_key: SecretStr


class EvalMessageRequest(BaseModel):

    text: str = Field(
        min_length=1,
        max_length=5000
    )
