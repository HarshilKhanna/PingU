from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql://pingu:pingu_secret@localhost/pingu_auth"
    REDIS_URL: str = "redis://localhost:6379"
    MONITOR_CONFIG_URL: str = "http://localhost:8001"
    METRICS_URL: str = "http://localhost:8002"
    ALERTING_URL: str = "http://localhost:8003"
    JWT_SECRET: str = "change_me_in_production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    RATE_LIMIT_REQUESTS: int = 100   # per window
    RATE_LIMIT_WINDOW: int = 60      # seconds

    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""

    # Razorpay
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    # Frontend base URL for Razorpay redirect
    FRONTEND_URL: str = "http://localhost:3000"

    model_config = {"env_file": ".env", "extra": "ignore"}



settings = Settings()

