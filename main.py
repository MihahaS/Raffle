import asyncio
import logging
from bot_instance import dp, bot
from raffle_bot import RaffleBot
import commands, callbacks
from config import logger, TOKEN

async def raffle_scheduler(bot_instance: RaffleBot):
    """Фоновая задача для проверки розыгрышей по расписанию"""
    while True:
        logger.info("Проверка")
        try:
            await bot_instance.check_scheduled_raffles()
        except Exception as e:
            logger.error(f"Ошибка в raffle_scheduler: {e}")
        await asyncio.sleep(60)

async def main():
    logger.info("Запуск бота...")
    asyncio.create_task(raffle_scheduler(callbacks.raffle_bot))
    await dp.start_polling(bot)

if __name__ == "__main__":
    if not TOKEN:
        logger.critical("Токен не найден!")
        exit(1)
    
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот остановлен")
    except Exception as e:
        logger.critical(f"Критическая ошибка: {e}", exc_info=True)