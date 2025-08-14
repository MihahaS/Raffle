from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import expression
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime


Base = declarative_base()

class Raffle(Base):
    """Модель розыгрыша"""
    __tablename__ = 'raffles'
    
    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    description = Column(String)
    date = Column(DateTime)
    winners_count = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)
    registration_open = Column(Boolean, default=True)
    
    participants = relationship("Participant", back_populates="raffle")
    winners = relationship("Winner", back_populates="raffle")

    def __str__(self):
        status = "🟢 Активен" if self.is_active else "🔴 Завершен"
        reg_status = "✅ Открыта" if self.registration_open else "❌ Закрыта"
        date_str = self.date.strftime("%d.%m.%Y %H:%M") if self.date else "Не назначено"
        return (
            f"<b>{self.title}</b>\n"
            f"Описание: {self.description}\n"
            f"Дата: {date_str}\n"
            f"Статус: {status}\n"
            f"Регистрация: {reg_status}\n"
            f"Участников: {len(self.participants)}\n"
            f"Победителей: {self.winners_count}"
        )

class Participant(Base):
    """Модель участника"""
    __tablename__ = 'participants'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False)
    username = Column(String)
    first_name = Column(String)
    last_name = Column(String)
    fullname = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    group = Column(String, nullable=False)
    registration_date = Column(DateTime, default=datetime.now)
    
    raffle_id = Column(String, ForeignKey('raffles.id'))
    raffle = relationship("Raffle", back_populates="participants")

class Winner(Base):
    """Модель победителя"""
    __tablename__ = 'winners'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String)
    user_id = Column(Integer, nullable=False)
    fullname = Column(String, nullable=False)
    group = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    prize = Column(String, default="Основной приз")
    draw_date = Column(DateTime, default=datetime.now)
    
    raffle_id = Column(String, ForeignKey('raffles.id'))
    raffle = relationship("Raffle", back_populates="winners")

class Admin(Base):
    __tablename__ = 'admins'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, nullable=False)
    username = Column(String)
    full_name = Column(String)
    is_superadmin = Column(Boolean, server_default=expression.false())

# Инициализация БД
engine = create_engine('sqlite:///raffle_bot.db', echo=True)
Base.metadata.create_all(engine)

# Асинхронная сессия
Session = sessionmaker(bind=engine)