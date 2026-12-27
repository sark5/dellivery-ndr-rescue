from pydantic_settings import  BaseSettings,SettingsConfigDict
class Settings(BaseSettings):
    app_name: str= "Delivery NDR Rescue"
    app_env:str ="developement"
    debug:bool=True
    tms_base_url:str=(
        "https://d2fx6o52qv8n2b.cloudfront.net"
    )
    tms_api_key:str=""

    tms_timeout_seconds:float=15.0
    tms_max_retries:int=4
    tms_requests_per_second:float=0.45
    tms_ndr_records_field: str = ""

    tms_ndr_awb_field: str = "awb"

    tms_ndr_id_field: str = "ndr_id"  

    tms_ndr_page_size: int = 50
    tms_test_awb: str = ""
    tms_test_pincode: str = ""
    database_url: str = "sqlite:///./ndr_rescue.db"
    model_config=SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    llm_enabled: bool = False

    llm_base_url: str = ""

    llm_api_key: str = ""

    llm_model: str = ""

    llm_timeout_seconds: float = 15.0

    llm_max_output_tokens: int = 500
    # Evaluation
    eval_hooks: bool = False
  
# Encryption
    outbox_encryption_key: str = ""

# TMS response contract
    tms_ndr_records_field: str = ""
    tms_ndr_awb_field: str = "awb"
    tms_ndr_id_field: str = "ndr_id"

# Must match the actual observed pincode response.
    tms_pincode_serviceable_field: str = ""

# TMS rate limiting
    tms_requests_per_second: float = 0.45

# Operations & Webhooks
    ops_api_token: str = ""
    tms_webhook_secret: str = ""
    reminder_delay_minutes: int = 180

settings=Settings()