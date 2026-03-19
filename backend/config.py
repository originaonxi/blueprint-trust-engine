import os
from dotenv import load_dotenv
load_dotenv()

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
DATABASE_URL = "sqlite:///./blueprint_trust.db"
UPLOAD_DIR = "uploads"
MAX_FILE_SIZE_MB = 50
