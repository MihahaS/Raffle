import random
from datetime import datetime
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardButton,
    KeyboardButton,
    ReplyKeyboardRemove,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
import aiohttp
import re
import config
import uuid
import bot_instance
from database import Session, Participant, Winner, Raffle, Admin

bot = bot_instance.bot
logger = config.logger
ADMIN_IDS = config.ADMIN_IDS
WEB_APP = config.WEB_APP

class RaffleBot:
    def __init__(self):
        self.session = Session()
        self.user_data = {}
        self.user_states = {}
        self.registration_steps = {}
        self.admin_ids = ADMIN_IDS 

    def __del__(self):
        self.session.close()

    async def get_raffle(self, raffle_id: str) -> Raffle:
        """Получить розыгрыш по ID"""
        return self.session.query(Raffle).filter(Raffle.id == raffle_id).first()
    
    async def get_participants(self, raffle_id: str):
        """Получить розыгрыш по ID"""
        return self.session.query(Participant).filter(Participant.raffle_id == raffle_id).all()
    
    async def get_winners(self, raffle_id: str):
        """Получить розыгрыш по ID"""
        return self.session.query(Winner).filter(Winner.raffle_id == raffle_id).all()

    async def get_active_raffles(self):
        """Получить активные розыгрыши с открытой регистрацией"""
        return self.session.query(Raffle).filter(
            Raffle.is_active == True,
            Raffle.registration_open == True
        ).all()

    async def is_admin(self, user_id: int) -> bool:
        """Проверка прав администратора"""
        return self.session.query(Admin).filter(Admin.user_id == user_id).first() is not None
    
    async def is_superadmin(self, user_id: int) -> bool:
        """Проверка прав суперадминистратора"""
        admin = self.session.query(Admin).filter(Admin.user_id == user_id).first()
        return admin.is_superadmin if admin else False
    
    async def add_admin(self, user_id: int, username: str, full_name: str, is_superadmin: bool = False):
        """Безопасное добавление администратора"""
        try:
            if self.session.query(Admin).filter(Admin.user_id == user_id).first():
                return False
                
            new_admin = Admin(
                user_id=user_id,
                username=username,
                full_name=full_name,
                is_superadmin=is_superadmin
            )
            
            self.session.add(new_admin)
            self.session.commit()
            return True
            
        except Exception as e:
            self.session.rollback()
            logger.error(f"Error adding admin: {e}")
            return False
    
    async def remove_admin(self, user_id: int):
        """Удаление администратора с проверками"""
        try:
            admin = self.session.query(Admin).filter(Admin.user_id == user_id).first()
            if not admin:
                return False
                
            if admin.is_superadmin:
                # Запрещаем удаление суперадмина
                return False
                
            self.session.delete(admin)
            self.session.commit()
            return True
            
        except Exception as e:
            self.session.rollback()
            logger.error(f"Error removing admin: {e}")
            return False
    
    async def list_admins(self):
        """Получение списка администраторов"""
        return self.session.query(Admin).all()

    async def start_registration(self, query: CallbackQuery):
        """Начинаем процесс регистрации с выбора розыгрыша"""
        user_id = query.from_user.id
        
        # Проверяем наличие активных розыгрышей
        active_raffles = await self.get_active_raffles()
        if not active_raffles:
            await query.answer("Нет активных розыгрышей!", show_alert=True)
            return
        
        # Проверяем, не зарегистрирован ли пользователь уже на все розыгрыши
        registered_all = True
        for raffle in active_raffles:
            if user_id not in raffle.participants:
                registered_all = False
                break
        
        if registered_all:
            await query.answer("Вы уже зарегистрированы на все активные розыгрыши!", show_alert=True)
            return

        # Предлагаем выбор розыгрыша
        self.registration_steps[user_id] = "select_raffle"
        await self.show_raffle_selection(user_id)
        await query.answer()

    async def show_raffle_selection(self, user_id: int):
        """Показать выбор розыгрышей для регистрации"""
        active_raffles = await self.get_active_raffles()
        builder = InlineKeyboardBuilder()
        
        for raffle in active_raffles:
            # Показываем только розыгрыши, на которые пользователь еще не зарегистрирован
            if user_id not in raffle.participants:
                builder.add(InlineKeyboardButton(
                    text=f"🎯 {raffle.title}",
                    callback_data=f"select_raffle_{raffle.id}"
                ))
        
        builder.adjust(1)
        builder.row(InlineKeyboardButton(
            text="🔙 Назад",
            callback_data="main_menu"
        ))
        
        await bot.send_message(
            chat_id=user_id,
            text="Выберите розыгрыш для участия:",
            reply_markup=builder.as_markup()
        )

    async def handle_raffle_selection(self, query: CallbackQuery, raffle_id: str):
        """Обработка выбора розыгрыша"""
        user_id = query.from_user.id
        raffle = await self.get_raffle(raffle_id)
        existing = self.session.query(Participant).filter(
            Participant.raffle_id == raffle_id,
            Participant.user_id == user_id
        ).first()
        
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
        
        # Проверяем, не зарегистрирован ли уже пользователь
        if existing:
            await query.answer("Вы уже участвуете в этом розыгрыше!", show_alert=True)
            return
        
        # Сохраняем выбранный розыгрыш
        self.user_data[user_id] = {"selected_raffle": raffle_id}
        self.registration_steps[user_id] = "waiting_fullname"
        
        await query.message.delete()
        await bot.send_message(
            chat_id=user_id,
            text=f"🎯 Вы выбрали: <b>{raffle.title}</b>\n\n👤 Теперь введите ваше ФИО полностью:",
            reply_markup=ReplyKeyboardRemove()
        )
        await query.answer()

    async def handle_fullname_input(self, message: Message):
        """Обработка ввода ФИО"""
        user_id = message.from_user.id
        if self.registration_steps.get(user_id) != "waiting_fullname":
            return

        fullname = message.text.strip()
        if len(fullname) < 5 or len(fullname) > 50:
            await message.answer("❌ ФИО должно быть от 5 до 50 символов. Попробуйте еще раз:")
            return

        self.registration_steps[user_id] = "waiting_group"
        self.user_data[user_id]["fullname"] = fullname
        
        await message.answer(
            "🎓 Теперь введите номер вашей учебной группы (например: ФН11-32Б):",
            reply_markup=ReplyKeyboardRemove()
        )

    async def handle_group_input(self, message: Message):
        """Обработка ввода группы"""
        user_id = message.from_user.id
        if self.registration_steps.get(user_id) != "waiting_group":
            return

        group = message.text.strip()
        if len(group) < 2 or len(group) > 20:
            await message.answer("❌ Номер группы должен быть от 2 до 20 символов. Попробуйте еще раз:")
            return

        self.registration_steps[user_id] = "waiting_phone"
        self.user_data[user_id]["group"] = group
        
        # Создаем клавиатуру для отправки контакта
        keyboard = ReplyKeyboardBuilder()
        keyboard.add(KeyboardButton(
            text="📱 Отправить контакт", 
            request_contact=True
        ))
        keyboard.adjust(1)
        
        await message.answer(
            "📱 Теперь введите ваш номер телефона или поделитесь контактом:",
            reply_markup=keyboard.as_markup(resize_keyboard=True, one_time_keyboard=True)
        )

    async def handle_phone_input(self, message: Message):
        """Обработка текстового ввода телефона"""
        user_id = message.from_user.id
        if self.registration_steps.get(user_id) != "waiting_phone":
            return

        phone = message.text.strip()
        if not self.validate_phone(phone):
            await message.answer("❌ Неверный формат телефона. Введите в формате +79991234567:")
            return

        await self.complete_registration(user_id, phone, message)

    async def handle_contact(self, message: Message):
        """Обработка отправленного контакта"""
        user_id = message.from_user.id
        if self.registration_steps.get(user_id) != "waiting_phone":
            return

        contact = message.contact
        if not contact or not contact.phone_number:
            await message.answer("❌ Не удалось получить контакт. Попробуйте еще раз:")
            return

        # Нормализация номера телефона
        phone = contact.phone_number
        if phone.startswith('+'):
            pass  # Уже в международном формате
        elif phone.startswith('8'):
            phone = '+7' + phone[1:]  # Российский номер
        elif phone.startswith('7'):
            phone = '+7' + phone[1:]  # Альтернативный российский формат
        else:
            phone = '+7' + phone  # Предполагаем российский номер

        await self.complete_registration(user_id, phone, message)

    def validate_phone(self, phone: str) -> bool:
        """Проверка формата телефона"""
        return re.match(r'^(\+7|7|8)\d{10}$', phone) is not None

    async def complete_registration(self, user_id: int, phone: str, message: Message):
        """Завершение регистрации"""
        try:
            user = await bot.get_chat(user_id)
            raffle_id = self.user_data[user_id]["selected_raffle"]
            raffle = await self.get_raffle(raffle_id)
            
            if not raffle:
                del self.user_data[user_id]
                del self.registration_steps[user_id]
                await message.answer("❌ Ошибка: розыгрыш не найден")
                return
                
            fullname = self.user_data[user_id]["fullname"]
            group = self.user_data[user_id]["group"]
            
            # Сохраняем участника
            participant = Participant(
                user_id=user_id,
                username=user.username,
                first_name=user.first_name,
                last_name=user.last_name,
                fullname=fullname,
                phone=phone,
                group=group,
                raffle_id=raffle_id
            )
        
            self.session.add(participant)
            self.session.commit()
            
            # Удаляем временные данные
            del self.user_data[user_id]
            del self.registration_steps[user_id]

            builder = InlineKeyboardBuilder()
            builder.row(
                InlineKeyboardButton(
                    text="Меню",
                    callback_data=f"main_menu"
                )
            )
            await message.answer(
                "✅ Регистрация завершена!\n\n"
                f"<b>Розыгрыш:</b> {raffle.title}\n"
                f"<b>ФИО:</b> {fullname}\n"
                f"<b>Группа:</b> {group}\n"
                f"<b>Телефон:</b> {phone}",
                reply_markup=builder.as_markup()
            )
            
            # Уведомление админа о новой регистрации
            if self.is_admin(user_id):
                await bot.send_message(
                    user_id,
                    f"📝 Новая регистрация на розыгрыш <b>{raffle.title}</b>:\n"
                    f"👤 Пользователь: @{user.username if user.username else user_id}\n"
                    f"👥 Всего участников: {len(raffle.participants)}"
                )
            
        except Exception as e:
            logger.error(f"Ошибка завершения регистрации {user_id}: {e}")
            await message.answer("❌ Ошибка регистрации. Попробуйте позже.")
    
    async def clear_sheet(self, session: aiohttp.ClientSession):
        try:
            async with session.post(
                WEB_APP,
                json={"action": "clear"},
                headers={"Content-Type": "application/json"},
                timeout=aiohttp.ClientTimeout(total=10)
            ) as response:
                if response.status != 200:
                    logger.error(f"HTTP ошибка очистки: {response.status}")
                    return False
                result = await response.json()
                return result.get("status") == "success"
        except Exception as e:
            logger.error(f"Ошибка очистки таблицы: {e}")
            return False

    async def export_to_google_sheets(self, raffle: Raffle):
        if not raffle.participants:
            return False
        all_participants = await self.get_participants(raffle.id)
        # try:
        async with aiohttp.ClientSession() as google_session:
            for participant in all_participants:
                # Формируем ФИО из доступных данных
                payload = {
                    "raffle_id": participant.raffle_id,
                    "raffle_title": raffle.title,
                    "user_id": participant.id,
                    "username": participant.username,
                    "fullname": participant.fullname,
                    "phone": participant.phone,
                    "group": participant.group,
                    "registration_date": datetime.now().strftime("%Y-%m-%d %H:%M")
                }
                async with google_session.post(
                    WEB_APP,
                    json=payload,
                    headers={"Content-Type": "application/json"}
                ) as response:
                    if response.status != 200:
                        logger.error(f"Ошибка экспорта {participant.user_id}: статус {response.status}")
                        return False
            return True
        # except Exception as e:
        #     logger.error(f"Ошибка экспорта: {e}")
        #     return False

    async def export_raffle_results(self, raffle: Raffle, winners: list[Participant]):
        try:
            async with aiohttp.ClientSession() as session:
                for winner in winners:
                    payload = {
                        "action": "add_winner",
                         "raffle_id": winner.raffle_id,
                        "raffle_title": raffle.title,
                        "user_id": winner.id,
                        "username": winner.username,
                        "fullname": winner.fullname,
                        "phone": winner.phone,
                        "group": winner.group,
                        "prize": "Основной приз",
                        "draw_date": datetime.now().strftime("%Y-%m-%d %H:%M")
                    }
                    async with session.post(
                        WEB_APP,
                        json=payload,
                        headers={"Content-Type": "application/json"}
                    ) as response:
                        if response.status != 200:
                            logger.error(f"Ошибка экспорта победителя {winner.id}")
        except Exception as e:
            logger.error(f"Ошибка экспорта результатов: {e}")

    async def show_main_menu(self, message_or_query: Message | CallbackQuery):
        user_id = message_or_query.from_user.id
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(text="🎁 Участвовать", callback_data="participate"),
            InlineKeyboardButton(text="📋 Правила", callback_data="rules")
        )
        builder.row(InlineKeyboardButton(text="🏆 Победители", callback_data="winners"))
        
        if self.is_admin(user_id):
            builder.row(InlineKeyboardButton(text="⚙️ Админ-панель", callback_data="admin_panel"))

        text = "Добро пожаловать в розыгрыши! Выберите действие:"
        if isinstance(message_or_query, Message):
            await message_or_query.answer(text, reply_markup=builder.as_markup())
        else:
            await message_or_query.message.edit_text(text, reply_markup=builder.as_markup())

    async def admin_panel(self, message_or_query: Message | CallbackQuery):
        user_id = message_or_query.from_user.id
        """Упрощенная админ-панель"""
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(text="➕ Создать розыгрыш", callback_data="create_raffle"),
            InlineKeyboardButton(text="📋 Список розыгрышей", callback_data="list_raffles")
        )
        if(self.is_superadmin(user_id)):
            builder.row(
                InlineKeyboardButton(text="👥 Управление админами", callback_data="manage_admins")
            )
        builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="main_menu"))

        await message_or_query.message.edit_text(
            "⚙️ Панель администратора:",
            reply_markup=builder.as_markup()
        )

    async def manage_admins(self, query: CallbackQuery):
        """Управление администраторами"""
        if not self.is_admin(query.from_user.id):
            await query.answer("Доступ запрещен!", show_alert=True)
            return
        
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(text="➕ Добавить админа", callback_data="add_admin"),
            InlineKeyboardButton(text="➖ Удалить админа", callback_data="remove_admin")
        )
        builder.row(
            InlineKeyboardButton(text="📋 Список админов", callback_data="list_admins")
        )
        builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="admin_panel"))

        await query.message.edit_text(
            "👥 Управление администраторами:",
            reply_markup=builder.as_markup()
        )
    
    async def add_admin_handler(self, query: CallbackQuery):
        """Обработчик добавления администратора"""
        if not self.is_superadmin(query.from_user.id):
            await query.answer("Доступ запрещен!", show_alert=True)
            return
        self.user_states[query.from_user.id] = {
            "state": "add_admin",
            "step": "waiting_user_id"
        }
        
        await query.message.edit_text(
            "Введите ID пользователя, которого хотите сделать администратором:",
            reply_markup=InlineKeyboardBuilder()
                .add(InlineKeyboardButton(text="🔙 Отмена", callback_data="manage_admins"))
                .as_markup()
        )
        await query.answer()
    
    async def handle_add_admin(self, message: Message, step = 0):
        """Обработка добавления администратора"""
        user_id = message.from_user.id
        state_data = self.user_states.get(user_id, {})
        
        if state_data.get("state") != "add_admin":
            return
        if(step == 0):
            try:
                new_admin_id = int(message.text.strip())
                if new_admin_id == user_id:
                    await message.answer("Вы уже администратор!")
                    return
                self.user_states[message.from_user.id] = {
                    "state": "add_admin",
                    "step": "waiting_fullname",
                    "new_admin_id": new_admin_id
                }
                
                await message.answer(
                    "Введите ФИО пользователя, которого хотите сделать администратором:",
                    reply_markup=InlineKeyboardBuilder()
                        .add(InlineKeyboardButton(text="🔙 Отмена", callback_data="manage_admins"))
                        .as_markup()
                )
            except ValueError:
                await message.answer("❌ Введите корректный ID пользователя (число)")
        elif(step == 1):
            new_admin_id = state_data.get("new_admin_id")
            new_admin_fullname = message.text
            user = await bot.get_chat(new_admin_id)
                
            success = await self.add_admin(new_admin_id, user.username, new_admin_fullname)
            if success:
                builder = InlineKeyboardBuilder()
                builder.add(InlineKeyboardButton(text="🔙 Назад", callback_data="manage_admins"))
                await message.answer(f"✅ Пользователь {new_admin_id} добавлен в администраторы", reply_markup=builder.as_markup())
                try:
                    await bot.send_message(
                        new_admin_id,
                        "🎉 Вас добавили в список администраторов бота!\n"
                        "Теперь вам доступна админ-панель."
                    )
                except Exception as e:
                    logger.error(f"Не удалось уведомить нового админа: {e}")
            else:
                await message.answer("❌ Этот пользователь уже администратор", reply_markup=builder.as_markup())
            
            # Очищаем состояние
            del self.user_states[user_id]
            
            # Возвращаем к управлению админами
            await self.manage_admins(await bot.get_chat(user_id))

    async def list_admins_handler(self, query: CallbackQuery):
        """Показать список администраторов"""
        if not self.is_admin(query.from_user.id):
            await query.answer("Доступ запрещен!", show_alert=True)
            return
        
        admins = await self.list_admins()
        text = "👥 Список администраторов:\n\n" + "\n".join(
            f"{i+1}. @{admin.username}" for i, admin in enumerate(admins))
        
        builder = InlineKeyboardBuilder()
        builder.add(InlineKeyboardButton(text="🔙 Назад", callback_data="manage_admins"))
        
        await query.message.edit_text(text, reply_markup=builder.as_markup())
    
    async def remove_admin_handler(self, query: CallbackQuery):
        """Обработчик удаления администратора"""
        if not self.is_admin(query.from_user.id):
            await query.answer("Доступ запрещен!", show_alert=True)
            return
        
        admins = await self.list_admins()
        if len(admins) <= 1:
            await query.answer("Нельзя удалить последнего администратора!", show_alert=True)
            return
        
        builder = InlineKeyboardBuilder()
        for admin in admins:
            if admin.user_id != query.from_user.id and not(admin.is_superadmin):  # Нельзя удалить себя и главного админа
                builder.add(InlineKeyboardButton(
                    text=f"❌ {admin.username}",
                    callback_data=f"confirm_remove_admin_{admin.user_id}"
                ))
        
        if builder.buttons:  # Если есть кого удалять
            builder.adjust(2)
            builder.row(InlineKeyboardButton(
                text="🔙 Назад",
                callback_data="manage_admins"
            ))
            
            await query.message.edit_text(
                "Выберите администратора для удаления:",
                reply_markup=builder.as_markup()
            )
        else:
            await query.answer("Нет администраторов для удаления!", show_alert=True)
    
    async def confirm_remove_admin(self, query: CallbackQuery, admin_id: int):
        """Подтверждение удаления администратора"""
        if not self.is_admin(query.from_user.id):
            await query.answer("Доступ запрещен!", show_alert=True)
            return
        
        if admin_id == ADMIN_IDS[0]:  # Главного админа нельзя удалить
            await query.answer("Нельзя удалить главного администратора!", show_alert=True)
            return
        
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(
                text="✅ Да, удалить",
                callback_data=f"execute_remove_admin_{admin_id}"
            ),
            InlineKeyboardButton(
                text="❌ Нет, отмена",
                callback_data="remove_admin"
            )
        )
        
        await query.message.edit_text(
            f"⚠️ Вы уверены, что хотите удалить администратора {admin_id}?",
            reply_markup=builder.as_markup()
        )
    
    async def execute_remove_admin(self, query: CallbackQuery, admin_id: int):
        """Выполнение удаления администратора"""
        if not self.is_admin(query.from_user.id):
            await query.answer("Доступ запрещен!", show_alert=True)
            return
        
        success = await self.remove_admin(admin_id)
        if success:
            await query.answer(f"Администратор {admin_id} удален!", show_alert=True)
            try:
                await bot.send_message(
                    admin_id,
                    "⛔ Вас удалили из списка администраторов бота."
                )
            except Exception as e:
                logger.error(f"Не удалось уведомить удаленного админа: {e}")
        else:
            await query.answer("Не удалось удалить администратора!", show_alert=True)
        
        await self.manage_admins(query)
    
    async def create_raffle(self, query: CallbackQuery):
        """Начать процесс создания розыгрыша"""
        self.user_states[query.from_user.id] = {
            "state": "create_raffle",
            "step": "title"
        }
        await query.message.edit_text(
            "📝 Введите название нового розыгрыша:",
            reply_markup=InlineKeyboardBuilder()
                .add(InlineKeyboardButton(text="🔙 Отмена", callback_data="admin_panel"))
                .as_markup()
        )
        await query.answer()

    async def handle_create_raffle(self, message: Message):
        """Обработка создания розыгрыша"""
        user_id = message.from_user.id
        state_data = self.user_states.get(user_id, {})
        
        if state_data.get("state") != "create_raffle":
            return
            
        step = state_data.get("step")
        text = message.text.strip()
        
        if step == "title":
            if len(text) < 3 or len(text) > 100:
                await message.answer("❌ Название должно быть от 3 до 100 символов. Попробуйте еще раз:")
                return
                
            state_data["title"] = text
            state_data["step"] = "description"
            self.user_states[user_id] = state_data
            
            await message.answer(
                "📝 Теперь введите описание розыгрыша:",
                reply_markup=InlineKeyboardBuilder()
                    .add(InlineKeyboardButton(text="🔙 Отмена", callback_data="admin_panel"))
                    .as_markup()
            )
            
        elif step == "description":
            if len(text) < 10 or len(text) > 500:
                await message.answer("❌ Описание должно быть от 10 до 500 символов. Попробуйте еще раз:")
                return
                
            raffle = Raffle(
                id=str(uuid.uuid4()),
                title= state_data["title"],
                description=text
            )
            self.session.add(raffle)
            self.session.commit()
            # Очищаем состояние
            del self.user_states[user_id]

            builder = InlineKeyboardBuilder()
            builder.row(
                InlineKeyboardButton(
                    text="Меню розыгрыша",
                    callback_data=f"raffle_detail_{raffle.id}"
                )
            )
            await message.answer(
                f"✅ Розыгрыш <b>{raffle.title}</b> успешно создан!\n"
                f"Описание: {raffle.description}",
                reply_markup=builder.as_markup()
            )

    async def list_raffles(self, query: CallbackQuery, edit: bool = True):
        """Показать список всех розыгрышей из БД"""
        # Получаем все розыгрыши из базы данных
        raffles = self.session.query(Raffle).all()
        
        if not raffles:
            await query.answer("Нет созданных розыгрышей!", show_alert=True)
            return
            
        builder = InlineKeyboardBuilder()
        
        # Проходим по всем розыгрышам из БД
        for raffle in raffles:
            status = "🟢" if raffle.is_active else "🔴"
            builder.add(InlineKeyboardButton(
                text=f"{status} {raffle.title}",
                callback_data=f"raffle_detail_{raffle.id}"
            ))
        
        builder.adjust(1)
        builder.row(InlineKeyboardButton(
            text="🔙 Назад",
            callback_data="admin_panel"
        ))
        
        text = "📋 Список розыгрышей:\n\nВыберите розыгрыш для управления:"
        
        if edit:
            await query.message.edit_text(text, reply_markup=builder.as_markup())
        else:
            await query.message.answer(text, reply_markup=builder.as_markup())

    async def raffle_detail(self, query: CallbackQuery, raffle_id: str):
        """Детальная информация о розыгрыше с новыми функциями"""
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        builder = InlineKeyboardBuilder()
        
        # Основные действия
        if raffle.is_active:
            builder.row(
                InlineKeyboardButton(
                    text="✏️ Редактировать",
                    callback_data=f"edit_raffle_{raffle_id}"
                ),
                InlineKeyboardButton(
                    text="🕒 Назначить время" if not raffle.date else "✏️ Изменить время",
                    callback_data=f"set_raffle_time_{raffle_id}"
                )
            )
            builder.row(
                InlineKeyboardButton(
                    text="✅ Открыть регистрацию" if not raffle.registration_open else "❌ Закрыть регистрацию",
                    callback_data=f"toggle_reg_{raffle_id}"
                ),
                InlineKeyboardButton(
                    text="👥 Участники",
                    callback_data=f"raffle_participants_{raffle_id}"
                )
            )
            # Новые функции для розыгрыша
            builder.row(
                InlineKeyboardButton(
                    text="🔢 Кол-во победителей",
                    callback_data=f"set_winners_count_{raffle_id}"
                ),
                InlineKeyboardButton(
                    text="📝 Экспорт участников",
                    callback_data=f"export_participants_{raffle_id}"
                )
            )
            builder.row(
                InlineKeyboardButton(
                    text="🎉 Провести розыгрыш",
                    callback_data=f"run_raffle_{raffle_id}"
                ),
                InlineKeyboardButton(
                    text="🏁 Завершить розыгрыш",
                    callback_data=f"complete_raffle_{raffle_id}"
                )
            )
        else:
            builder.row(
                InlineKeyboardButton(
                    text="👥 Участники",
                    callback_data=f"raffle_participants_{raffle_id}"
                ),
                InlineKeyboardButton(
                    text="🏆 Победители",
                    callback_data=f"raffle_winners_{raffle_id}"
                )
            )
            builder.row(
                InlineKeyboardButton(
                    text="📝 Экспорт результатов",
                    callback_data=f"export_winners_{raffle_id}"
                )
            )
        
        builder.row(
            InlineKeyboardButton(
                text="🗑️ Удалить розыгрыш",
                callback_data=f"delete_raffle_{raffle_id}"
            )
        )
        builder.row(InlineKeyboardButton(
            text="🔙 Назад",
            callback_data="list_raffles"
        ))
        
        await query.message.edit_text(
            str(raffle),
            reply_markup=builder.as_markup()
        )

    async def toggle_registration(self, query: CallbackQuery, raffle_id: str):
        """Переключение статуса регистрации"""
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        raffle.registration_open = not raffle.registration_open
        status = "открыта" if raffle.registration_open else "закрыта"
        await query.answer(f"Регистрация {status}!", show_alert=True)
        await self.raffle_detail(query, raffle_id)

    async def edit_raffle(self, query: CallbackQuery, raffle_id: str):
        """Редактирование розыгрыша"""
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        self.user_states[query.from_user.id] = {
            "state": "edit_raffle",
            "raffle_id": raffle_id,
            "step": "title"
        }
        
        builder = InlineKeyboardBuilder()
        builder.add(InlineKeyboardButton(
            text="🔙 Отмена",
            callback_data=f"raffle_detail_{raffle_id}"
        ))
        
        await query.message.edit_text(
            f"✏️ Редактирование розыгрыша: <b>{raffle.title}</b>\n\n"
            "Введите новое название или нажмите /skip чтобы оставить текущее:",
            reply_markup=builder.as_markup()
        )

    async def handle_edit_raffle(self, message: Message):
        """Обработка редактирования розыгрыша"""
        user_id = message.from_user.id
        state_data = self.user_states.get(user_id, {})
        
        if state_data.get("state") != "edit_raffle":
            return
            
        raffle_id = state_data.get("raffle_id")
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await message.answer("❌ Розыгрыш не найден!")
            return
            
        step = state_data.get("step")
        text = message.text.strip()
        
        builder = InlineKeyboardBuilder()
        builder.add(InlineKeyboardButton(
            text="🔙 Отмена",
            callback_data=f"raffle_detail_{raffle_id}"
        ))
        
        if step == "title":
            if text != "/skip":
                if len(text) < 3 or len(text) > 100:
                    await message.answer("❌ Название должно быть от 3 до 100 символов. Попробуйте еще раз:")
                    return
                raffle.title = text
                
            state_data["step"] = "description"
            self.user_states[user_id] = state_data
            
            await message.answer(
                "Введите новое описание или /skip чтобы оставить текущее:",
                reply_markup=builder.as_markup()
            )
            
        elif step == "description":
            if text != "/skip":
                if len(text) < 10 or len(text) > 500:
                    await message.answer("❌ Описание должно быть от 10 до 500 символов. Попробуйте еще раз:")
                    return
                raffle.description = text
            self.session.commit()
            # Завершение редактирования
            del self.user_states[user_id]
            builder = InlineKeyboardBuilder()
            builder.add(InlineKeyboardButton(
            text="🔙 Отмена",
            callback_data=f"raffle_detail_{raffle_id}"
        ))
            await message.answer(
                f"✅ Розыгрыш <b>{raffle.title}</b> успешно обновлен!",
                reply_markup=builder.as_markup()
            )
            await self.raffle_detail(await bot.get_chat(user_id), raffle_id)

    async def set_raffle_time(self, query: CallbackQuery, raffle_id: str):
        """Установка времени розыгрыша"""
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        self.user_states[query.from_user.id] = {
            "state": "set_raffle_time",
            "raffle_id": raffle_id
        }
        
        builder = InlineKeyboardBuilder()
        builder.add(InlineKeyboardButton(
            text="🔙 Отмена",
            callback_data=f"raffle_detail_{raffle_id}"
        ))
        
        await query.message.edit_text(
            "⏰ Введите дату и время розыгрыша в формате ДД.ММ.ГГГГ ЧЧ:ММ\n"
            "Пример: 25.12.2023 15:30\n\n"
            "Или отправьте /cancel для отмены",
            reply_markup=builder.as_markup()
        )

    async def handle_set_raffle_time(self, message: Message):
        """Обработка установки времени розыгрыша"""
        user_id = message.from_user.id
        state_data = self.user_states.get(user_id, {})
        
        if state_data.get("state") != "set_raffle_time":
            return
            
        raffle_id = state_data.get("raffle_id")
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await message.answer("❌ Розыгрыш не найден!")
            return
            
        try:
            date_str, time_str = message.text.split()
            day, month, year = map(int, date_str.split('.'))
            hour, minute = map(int, time_str.split(':'))
            raffle.date = datetime(year, month, day, hour, minute)
            
            if raffle.date < datetime.now():
                await message.answer("❌ Указана прошедшая дата!")
                return
            
            self.session.commit()
            builder = InlineKeyboardBuilder()
            builder.add(InlineKeyboardButton(
            text="🔙 Отмена",
            callback_data=f"raffle_detail_{raffle_id}"
            ))
            
            await message.answer(
                f"✅ Время розыгрыша установлено: {raffle.date.strftime('%d.%m.%Y %H:%M')}\n"
                f"Розыгрыш будет проведен автоматически в указанное время.",
                reply_markup=builder.as_markup()
            )
            
            del self.user_states[user_id]
            
        except Exception as e:
            await message.answer(
                "❌ Неверный формат! Используйте ДД.ММ.ГГГГ ЧЧ:ММ"
            )
            logger.error(f"Ошибка обработки даты: {e}")

    async def check_scheduled_raffles(self):
        """Проверка розыгрышей по расписанию"""
        now = datetime.now()
        raffles = self.session.query(Raffle).filter(
            Raffle.is_active == True,
            Raffle.date.isnot(None),
            Raffle.date <= now
        ).all()
        
        for raffle in raffles:
            try:
                participants = await self.get_participants(raffle.id)
                if participants:
                    # Проводим розыгрыш
                    winners = random.sample(
                        participants,
                        min(raffle.winners_count, len(participants))
                    )
                    
                    # Сохраняем победителей
                    for winner in winners:
                        winner_entity = Winner(
                            user_id=winner.user_id,
                            username=winner.username,
                            fullname=winner.fullname,
                            phone=winner.phone,
                            group=winner.group,
                            raffle_id=winner.raffle_id
                        )
                        self.session.add(winner_entity)
                    
                    # Закрываем розыгрыш
                    raffle.is_active = False
                    raffle.registration_open = False
                    self.session.commit()
                    
                    # Уведомляем победителей
                    for winner in winners:
                        try:
                            await bot.send_message(
                                winner.user_id,
                                f"🎉 Поздравляем! Вы выиграли в розыгрыше <b>{raffle.title}</b>!"
                            )
                        except Exception as e:
                            logger.error(f"Не удалось уведомить победителя {winner.user_id}: {e}")
                    
                    # Уведомляем админов
                    for admin in await self.list_admins():
                        try:
                            await bot.send_message(
                                admin.user_id,
                                f"🏆 Розыгрыш <b>{raffle.title}</b> проведен автоматически!\n"
                                f"Победителей: {len(winners)}\n"
                                f"Участников: {len(participants)}"
                            )
                        except Exception as e:
                            logger.error(f"Не удалось уведомить админа {admin.user_id}: {e}")
                    
                    # Экспорт результатов
                    await self.export_raffle_results(raffle, winners)
                    
            except Exception as e:
                logger.error(f"Ошибка при автоматическом проведении розыгрыша {raffle.id}: {e}")
                self.session.rollback()

    async def delete_raffle(self, query: CallbackQuery, raffle_id: str):
        """Удаление розыгрыша"""
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        # Подтверждение удаления
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(
                text="✅ Да, удалить",
                callback_data=f"confirm_delete_{raffle_id}"
            ),
            InlineKeyboardButton(
                text="❌ Нет, отмена",
                callback_data=f"raffle_detail_{raffle_id}"
            )
        )
        
        await query.message.edit_text(
            f"⚠️ Вы уверены, что хотите удалить розыгрыш <b>{raffle.title}</b>?",
            reply_markup=builder.as_markup()
        )

    async def confirm_delete_raffle(self, query: CallbackQuery, raffle_id: str):
        """Подтверждение удаления розыгрыша из БД"""
        try:
            # Начинаем новую транзакцию
            self.session.rollback()
            
            # Получаем розыгрыш из БД
            raffle = self.session.query(Raffle).filter(Raffle.id == raffle_id).first()
            
            if not raffle:
                await query.answer("Розыгрыш не найден!", show_alert=True)
                return
                
            # Сохраняем название для сообщения
            raffle_title = raffle.title
            
            # Удаляем связанных участников
            self.session.query(Participant).filter(
                Participant.raffle_id == raffle_id
            ).delete()
            
            # Удаляем сам розыгрыш
            self.session.delete(raffle)
            self.session.commit()
            
            await query.answer(f"Розыгрыш {raffle_title} удален!", show_alert=True)
            await self.list_raffles(query)
            
        except Exception as e:
            self.session.rollback()
            logger.error(f"Ошибка при удалении розыгрыша {raffle_id}: {e}")
            await query.answer("Ошибка при удалении розыгрыша!", show_alert=True)
        await self.show_main_menu(query)

    async def complete_raffle(self, query: CallbackQuery, raffle_id: str, export: bool = True):
        """Завершение розыгрыша с выбором победителей"""
        raffle = await self.get_raffle(raffle_id)
        participants_list = await self.get_participants(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        if not raffle.participants:
            await query.answer("Нет участников для розыгрыша!", show_alert=True)
            return
            
        # Выбираем победителей
        winners = random.sample(
            participants_list, 
            min(raffle.winners_count, len(raffle.participants)))
        raffle.is_active = False
        raffle.registration_open = False
        
        # Экспорт результатов при необходимости
        if export:
            await self.export_raffle_results(raffle, winners)
        
        # Формируем информацию о победителях
        winners_info = []
        for winner_id in winners:
            winner = Winner(
                user_id=winner_id.user_id,
                username=winner_id.username,
                fullname=winner_id.fullname,
                phone=winner_id.phone,
                group=winner_id.group,
                raffle_id=winner_id.raffle_id
            )
            self.session.add(winner)
            
            # Уведомление победителю
            try:
                await bot.send_message(
                    winner_id.user_id,
                    f"🎉 Поздравляем! Вы выиграли в розыгрыше <b>{raffle.title}</b>!"
                )
            except Exception as e:
                logger.error(f"Не удалось уведомить победителя {winner_id}: {e}")
        self.session.commit()
        # Отчет админу
        await bot.send_message(
            query.from_user.id,
            f"🏆 Победители розыгрыша <b>{raffle.title}</b>:\n" +
            "\n".join(f"{i+1}. {winner['name']} ({winner['group']})" 
                     for i, winner in enumerate(winners_info)) +
            f"\n\nУчастников: {len(raffle.participants)}"
        )
        
        await query.answer("Розыгрыш завершен!", show_alert=True)
        await self.raffle_detail(query, raffle_id)

    async def raffle_participants(self, query: CallbackQuery, raffle_id: str):
        """Показать участников конкретного розыгрыша"""
        raffle = await self.get_raffle(raffle_id)
        participants_list = await self.get_participants(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        if not participants_list:
            await query.answer("Нет участников!", show_alert=True)
            return

        builder = InlineKeyboardBuilder()
        builder.add(InlineKeyboardButton(
            text="🔙 Назад", 
            callback_data=f"raffle_detail_{raffle_id}"
        ))

        await query.message.edit_text(
            f"👥 Участники розыгрыша <b>{raffle.title}</b> ({len(participants_list)}):\n\n" +
            "\n".join(f"{i+1}. "  + (f"@{user.username}" if user.username else f"ID: {user.user_id}")  + f" Телефон: {user.phone}" for i, user in enumerate(participants_list)),
            reply_markup=builder.as_markup()
        )

    async def raffle_winners(self, query: CallbackQuery, raffle_id: str):
        """Показать победителей конкретного розыгрыша"""
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        if not raffle.winners:
            await query.answer("Нет победителей!", show_alert=True)
            return

        winners_list = await self.get_winners(raffle_id)

        builder = InlineKeyboardBuilder()
        builder.add(InlineKeyboardButton(
            text="🔙 Назад", 
            callback_data=f"raffle_detail_{raffle_id}"
        ))

        await query.message.edit_text(
            f"🏆 Победители розыгрыша <b>{raffle.title}</b>:\n\n" +
            "\n".join(f"{i+1}. "  + (f"@{winner.username}" if winner.username else f"ID: {winner.user_id}") for i, winner in enumerate(winners_list)),
            reply_markup=builder.as_markup()
        )

    async def show_rules(self, query: CallbackQuery):
        text = (
            "📜 Правила участия:\n\n"
            "1. Для участия в розыгрыше необходимо зарегистрироваться\n"
            "2. Один пользователь может участвовать в нескольких розыгрышах\n"
            "3. Победители выбираются случайным образом\n"
            "4. Результаты розыгрыша окончательны и не подлежат пересмотру"
        )
        builder = InlineKeyboardBuilder()
        builder.add(InlineKeyboardButton(text="🔙 Назад", callback_data="main_menu"))
        await query.message.edit_text(text, reply_markup=builder.as_markup())

    async def show_winners(self, query: CallbackQuery):
        """Показывает список всех победителей"""
        try:
            # Получаем завершенные розыгрыши
            closed_raffles = self.session.query(Raffle).filter(
                Raffle.is_active == False
            ).all()

            if not closed_raffles:
                text = "🏆 Победители еще не определены"
            else:
                text = "🏆 Последние победители:\n\n"
                
                for raffle in closed_raffles:
                    # Получаем победителей для каждого розыгрыша
                    winners = self.session.query(Winner).filter(
                        Winner.raffle_id == raffle.id
                    ).all()
                    
                    if winners:
                        text += f"<b>{raffle.title}</b>:\n"
                        for i, winner in enumerate(winners, 1):
                            # Получаем данные пользователя
                            participant = self.session.query(Participant).filter(
                                Participant.user_id == winner.user_id,
                                Participant.raffle_id == raffle.id
                            ).first()
                            
                            if participant:
                                winner_name = participant.fullname or f"{participant.first_name} {participant.last_name}"
                                text += f"{i}. {winner_name}"
                                if participant.group:
                                    text += f" ({participant.group})"
                                text += "\n"
                        text += "\n"

            builder = InlineKeyboardBuilder()
            builder.add(InlineKeyboardButton(
                text="🔙 Назад", 
                callback_data="main_menu"
            ))

            await query.message.edit_text(
                text,
                reply_markup=builder.as_markup()
            )

        except Exception as e:
            logger.error(f"Ошибка в show_winners: {e}")
            await query.answer("Произошла ошибка при получении списка победителей")

    async def set_winners_count(self, query: CallbackQuery, raffle_id: str):
        """Установка количества победителей"""
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        self.user_states[query.from_user.id] = {
            "state": "set_winners_count",
            "raffle_id": raffle_id
        }
        
        builder = InlineKeyboardBuilder()
        builder.add(InlineKeyboardButton(
            text="🔙 Отмена",
            callback_data=f"raffle_detail_{raffle_id}"
        ))
        
        await query.message.edit_text(
            f"🔢 Введите количество победителей для розыгрыша <b>{raffle.title}</b>):",
            reply_markup=builder.as_markup()
        )

    async def handle_set_winners_count(self, message: Message):
        """Обработка установки количества победителей"""
        user_id = message.from_user.id
        state_data = self.user_states.get(user_id, {})
        
        if state_data.get("state") != "set_winners_count":
            return
            
        raffle_id = state_data.get("raffle_id")
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await message.answer("❌ Розыгрыш не найден!")
            return
            
        try:
            count = int(message.text.strip())
            if count <= 0:
                await message.answer("❌ Количество должно быть больше 0")
                return
                
            raffle.winners_count = count

            self.session.commit()

            builder = InlineKeyboardBuilder()
            builder.add(InlineKeyboardButton(
            text="🔙 Отмена",
            callback_data=f"raffle_detail_{raffle_id}"
            ))
            await message.answer(
                f"✅ Количество победителей установлено: {count}",
                reply_markup=builder.as_markup()
            )
            
            # Очищаем состояние
            del self.user_states[user_id]
            
        except ValueError:
            await message.answer("❌ Введите число!")

    async def export_participants(self, query: CallbackQuery, raffle_id: str):
        """Экспорт участников конкретного розыгрыша"""
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        if not raffle.participants:
            await query.answer("Нет участников для экспорта!", show_alert=True)
            return
            
        success = await self.export_to_google_sheets(raffle)
        if success:
            await query.answer("✅ Участники экспортированы в Google Таблицы!", show_alert=True)
        else:
            await query.answer("❌ Ошибка экспорта!", show_alert=True)

    async def run_raffle(self, query: CallbackQuery, raffle_id: str):
        """Запуск розыгрыша с подтверждением"""
        raffle = await self.get_raffle(raffle_id)
        if not raffle:
            await query.answer("Розыгрыш не найден!", show_alert=True)
            return
            
        if not raffle.participants:
            await query.answer("Нет участников для розыгрыша!", show_alert=True)
            return
            
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(
                text="✅ С экспортом",
                callback_data=f"complete_export_{raffle_id}"
            ),
            InlineKeyboardButton(
                text="🚫 Без экспорта",
                callback_data=f"complete_no_export_{raffle_id}"
            )
        )
        builder.row(InlineKeyboardButton(
            text="🔙 Отмена",
            callback_data=f"raffle_detail_{raffle_id}"
        ))
        
        await query.message.edit_text(
            f"⚠️ Вы уверены, что хотите провести розыгрыш <b>{raffle.title}</b>?\n"
            f"Участников: {len(raffle.participants)}\n"
            f"Будет выбрано победителей: {raffle.winners_count}",
            reply_markup=builder.as_markup()
        )
        await query.answer()