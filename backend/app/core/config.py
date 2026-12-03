from pydantic_settings import BaseSettings, SettingsConfigDict
from urllib.parse import quote_plus

class Settings(BaseSettings):
    APP_NAME:str
    ENVIRONMENT:str
    DEBUG:bool

    DB_USER:str
    DB_PASSWORD:str
    DB_HOST:str
    DB_PORT:int
    DB_NAME:str

    ENCRYPTION_KEY: str

    GITHUB_OAUTH_CLIENT_ID: str
    GITHUB_OAUTH_CLIENT_SECRET: str
    GITHUB_OAUTH_REDIRECT_URI: str
    # Extra registered callbacks (comma separated); the one on the host the
    # sign-in started on is used, so web (localhost) and phone (ngrok) both work.
    GITHUB_OAUTH_REDIRECT_URIS: str = ""
    FRONTEND_URL: str 

    SESSION_EXPIRY_DAYS : int
    
    GITHUB_APP_SLUG: str
    GITHUB_APP_ID: int
    GITHUB_APP_CLIENT_ID: str
    GITHUB_APP_CLIENT_SECRET: str
    GITHUB_APP_PRIVATE_KEY_PATH: str

    GITHUB_WEBHOOK_SECRET: str

    QDRANT_URL:str
    QDRANT_COLLECTION: str

    REDIS_URL: str = "redis://localhost:6379/0"
    OLLAMA_BASE_URL: str = "http://ollama:11434"
    OLLAMA_MODEL: str = "qwen2.5-coder:7b"
    # CPU inference of a full document can exceed 15 min; a timeout throws
    # the partial work away and the retry starts from scratch.
    OLLAMA_GENERATION_TIMEOUT_SECONDS: int = 3600
    # Context window (prompt + answer). Ollama's default (~2-4k) silently
    # truncated the repository context to less than half.
    OLLAMA_NUM_CTX: int = 8192

    # Test generation sandbox: generated tests run in throwaway Podman
    # containers created through the Podman API socket. Only the test-runner
    # worker mounts the socket (see compose.yaml).
    SANDBOX_SOCKET_PATH: str = "/var/run/podman/podman.sock"
    SANDBOX_PYTHON_IMAGE: str = "docker.io/library/python:3.12-slim"
    SANDBOX_NODE_IMAGE: str = "docker.io/library/node:22-slim"
    # One test file, one side (before or after the change).
    SANDBOX_TEST_TIMEOUT_SECONDS: int = 120
    # Installing a project's dependencies into a cached sandbox image.
    SANDBOX_INSTALL_TIMEOUT_SECONDS: int = 1500
    SANDBOX_MEMORY_MB: int = 1536
    TEST_GENERATION_MAX_TARGETS: int = 10

    # Neo4j knowledge graph. Inside the Podman network use bolt://neo4j:7687.
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USERNAME: str = "neo4j"
    NEO4J_PASSWORD: str = ""

    # Firebase Cloud Messaging (mobile push). Leave empty to disable push;
    # notifications are still stored and listed in the mobile app.
    FIREBASE_CREDENTIALS_PATH: str = ""

    # Public HTTPS address of this API (e.g. the ngrok URL). Used for images
    # the phone downloads, such as the status badge on notifications.
    PUBLIC_BASE_URL: str = ""

    # Extra CORS origins (comma separated) for non-localhost web clients.
    CORS_EXTRA_ORIGINS: str = ""

    # Where GitHub sign-in may return to besides FRONTEND_URL (comma
    # separated origins). Default: the Flutter app running in a browser.
    OAUTH_ALLOWED_RETURN_ORIGINS: str = "http://localhost:5050,http://127.0.0.1:5050"

    model_config = SettingsConfigDict(
        env_file = ".env",
        env_file_encoding = "utf-8",
        extra="ignore"
    )

    @property
    def DATABASE_URL(self)->str:
        ENCODED_DB_USER = quote_plus(self.DB_USER)
        ENCODED_DB_PASSWORD = quote_plus(self.DB_PASSWORD)

        return (
            f"postgresql+psycopg://"
            f"{ENCODED_DB_USER}:{ENCODED_DB_PASSWORD}@"
            f"{self.DB_HOST}:{self.DB_PORT}/"
            f"{self.DB_NAME}"
        )


settings = Settings()



