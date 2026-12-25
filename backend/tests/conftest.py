"""Use an isolated database even when backend/.env points at Supabase."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_database = TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{_database.name}/tests.db"
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["EMAIL_PROVIDER"] = "console"
os.environ["BLOCKCHAIN_ENABLED"] = "false"
