from aiogram import F
from aiogram.types import CallbackQuery

from bot_instance import dp
from raffle_bot import RaffleBot

# Инициализация бота
raffle_bot = RaffleBot()

@dp.callback_query(F.data == "participate")
async def participate_handler(query: CallbackQuery):
    await raffle_bot.start_registration(query)

@dp.callback_query(F.data == "admin_panel")
async def admin_panel_handler(query: CallbackQuery):
    await raffle_bot.admin_panel(query)

@dp.callback_query(F.data == "main_menu")
async def back_to_menu(query: CallbackQuery):
    await raffle_bot.show_main_menu(query)

@dp.callback_query(F.data == "list_raffles")
async def list_raffles_handler(query: CallbackQuery):
    await raffle_bot.list_raffles(query)

@dp.callback_query(F.data.startswith("raffle_detail_"))
async def raffle_detail_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.raffle_detail(query, raffle_id)

@dp.callback_query(F.data.startswith("toggle_reg_"))
async def toggle_reg_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.toggle_registration(query, raffle_id)

@dp.callback_query(F.data.startswith("edit_raffle_"))
async def edit_raffle_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.edit_raffle(query, raffle_id)

@dp.callback_query(F.data.startswith("set_raffle_time_"))
async def set_raffle_time_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[3]
    await raffle_bot.set_raffle_time(query, raffle_id)

@dp.callback_query(F.data.startswith("delete_raffle_"))
async def delete_raffle_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.delete_raffle(query, raffle_id)

@dp.callback_query(F.data.startswith("confirm_delete_"))
async def confirm_delete_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.confirm_delete_raffle(query, raffle_id)

@dp.callback_query(F.data.startswith("complete_raffle_"))
async def complete_raffle_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.complete_raffle(query, raffle_id)

@dp.callback_query(F.data.startswith("raffle_participants_"))
async def raffle_participants_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.raffle_participants(query, raffle_id)

@dp.callback_query(F.data.startswith("raffle_winners_"))
async def raffle_winners_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.raffle_winners(query, raffle_id)

@dp.callback_query(F.data.startswith("select_raffle_"))
async def select_raffle_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.handle_raffle_selection(query, raffle_id)

@dp.callback_query(F.data == "create_raffle")
async def create_raffle_handler(query: CallbackQuery):
    await raffle_bot.create_raffle(query)

@dp.callback_query(F.data == "rules")
async def show_rules_handler(query: CallbackQuery):
    await raffle_bot.show_rules(query)

@dp.callback_query(F.data == "winners")
async def show_winners_handler(query: CallbackQuery):
    await raffle_bot.show_winners(query)

@dp.callback_query(F.data.startswith("set_winners_count_"))
async def set_winners_count_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[3]
    await raffle_bot.set_winners_count(query, raffle_id)

@dp.callback_query(F.data.startswith("export_participants_"))
async def export_participants_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.export_participants(query, raffle_id)

@dp.callback_query(F.data.startswith("export_winners_"))
async def export_winners_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    raffle = await raffle_bot.get_raffle(raffle_id)
    if raffle and raffle.winners:
        await raffle_bot.export_raffle_results(raffle, raffle.winners)
        await query.answer("✅ Победители экспортированы!", show_alert=True)
    else:
        await query.answer("❌ Нет победителей для экспорта!", show_alert=True)

@dp.callback_query(F.data.startswith("run_raffle_"))
async def run_raffle_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.run_raffle(query, raffle_id)

@dp.callback_query(F.data.startswith("complete_export_"))
async def complete_export_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[2]
    await raffle_bot.complete_raffle(query, raffle_id, export=True)

@dp.callback_query(F.data.startswith("complete_no_export_"))
async def complete_no_export_handler(query: CallbackQuery):
    raffle_id = query.data.split("_")[3]
    await raffle_bot.complete_raffle(query, raffle_id, export=False)

@dp.callback_query(F.data == "manage_admins")
async def manage_admins_handler(query: CallbackQuery):
    await raffle_bot.manage_admins(query)

@dp.callback_query(F.data == "add_admin")
async def add_admin_handler(query: CallbackQuery):
    await raffle_bot.add_admin_handler(query)

@dp.callback_query(F.data == "remove_admin")
async def remove_admin_handler(query: CallbackQuery):
    await raffle_bot.remove_admin_handler(query)

@dp.callback_query(F.data == "list_admins")
async def list_admins_handler(query: CallbackQuery):
    await raffle_bot.list_admins_handler(query)

@dp.callback_query(F.data.startswith("confirm_remove_admin_"))
async def confirm_remove_admin_handler(query: CallbackQuery):
    admin_id = int(query.data.split("_")[3])
    await raffle_bot.confirm_remove_admin(query, admin_id)

@dp.callback_query(F.data.startswith("execute_remove_admin_"))
async def execute_remove_admin_handler(query: CallbackQuery):
    admin_id = int(query.data.split("_")[3])
    await raffle_bot.execute_remove_admin(query, admin_id)