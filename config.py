import os
import logging
from dotenv import load_dotenv

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Загрузка конфигурации
load_dotenv(r'D:\proj\sett.env')
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [int(id_str) for id_str in os.getenv("ADMIN_IDS").split(",")] if os.getenv("ADMIN_IDS") else []
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")
WEB_APP = os.getenv("WEB_APP")