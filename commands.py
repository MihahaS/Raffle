from aiogram import F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import (
    Message,
    InlineKeyboardButton,
    ReplyKeyboardRemove,
)
from bot_instance import dp
from raffle_bot import RaffleBot, bot
import callbacks

raffle_bot = callbacks.raffle_bot
@dp.message(Command("start", "cancel"))
async def cmd_start(message: Message):
    if message.from_user.id in raffle_bot.user_states:
        del raffle_bot.user_states[message.from_user.id]
    await raffle_bot.show_main_menu(message)

@dp.message(Command("skip"))
async def cmd_skip(message: Message):
    user_id = message.from_user.id
    state_data = raffle_bot.user_states.get(user_id, {})
    
    if state_data.get("state") in ["edit_raffle"]:
        await message.answer("Пропущено!")
        await raffle_bot.handle_edit_raffle(message)
    else:
        await message.answer("Нечего пропускать!")

@dp.message(Command("add_admin"))
async def add_admin_command(message: Message):
    if not await raffle_bot.is_superadmin(message.from_user.id):
        await message.answer("❌ Недостаточно прав!")
        return
        
    try:
        _, user_id, full_name = message.text.split(maxsplit=2)
        user_id = int(user_id)
        
        user = await bot.get_chat(user_id)
        builder = InlineKeyboardBuilder()
        builder.add(InlineKeyboardButton(text="🔙 Назад", callback_data="manage_admins"))
        
        if await raffle_bot.add_admin(user_id, user.username, full_name):
            await message.answer(f"✅ Администратор {full_name} добавлен!", reply_markup=builder.as_markup())
        else:
            await message.answer("❌ Ошибка добавления администратора", reply_markup=builder.as_markup())
            
    except Exception as e:
        await message.answer("❌ Неверный формат команды. Используйте: /add_admin user_id username \"Full Name\"", reply_markup=builder.as_markup() )

@dp.message(Command("cancel"))
async def cmd_cancel(message: Message):
    user_id = message.from_user.id
    if user_id in raffle_bot.user_states:
        del raffle_bot.user_states[user_id]
    await message.answer("Действие отменено", reply_markup=ReplyKeyboardRemove())
    await raffle_bot.show_main_menu(message)

@dp.message(F.contact)
async def handle_contact_message(message: Message):
    """Обработчик сообщений с контактами"""
    await raffle_bot.handle_contact(message)

@dp.message(F.text & ~F.command())
async def handle_text_messages(message: Message):
    user_id = message.from_user.id
    current_step = raffle_bot.registration_steps.get(user_id)
    state_data = raffle_bot.user_states.get(user_id, {})
    
    if current_step == "waiting_fullname":
        await raffle_bot.handle_fullname_input(message)
    elif current_step == "waiting_group":
        await raffle_bot.handle_group_input(message)
    elif current_step == "waiting_phone":
        await raffle_bot.handle_phone_input(message)
    elif state_data.get("state") == "set_raffle_time":
        await raffle_bot.handle_set_raffle_time(message)
    elif state_data.get("state") == "create_raffle":
        await raffle_bot.handle_create_raffle(message)
    elif state_data.get("state") == "edit_raffle":
        await raffle_bot.handle_edit_raffle(message)
    elif state_data.get("state") == "set_winners_count":
        await raffle_bot.handle_set_winners_count(message)
    elif state_data.get("state") == "add_admin":
        if(state_data.get("step") == "waiting_user_id"):
            await raffle_bot.handle_add_admin(message)
        elif(state_data.get("step") == "waiting_fullname"):
            await raffle_bot.handle_add_admin(message, 1)