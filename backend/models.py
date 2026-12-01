from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime
from sqlalchemy.orm import mapped_column, relationship
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector
from .database import Base

class User(Base):
    __tablename__ = "users"

    id = mapped_column(Integer, primary_key=True, index=True)
    name = mapped_column(String(100))
    email = mapped_column(String(100), unique=True, index=True)
    password_hash = mapped_column(String(255))
    created_at = mapped_column(DateTime(timezone=True), server_default=func.now())

    notes = relationship("Note", back_populates="owner")

class Note(Base):
    __tablename__ = "notes"

    id = mapped_column(Integer, primary_key=True, index=True)
    user_id = mapped_column(Integer, ForeignKey("users.id"))
    title = mapped_column(String(200))
    content = mapped_column(Text)
    embedding = mapped_column(Vector(384))
    created_at = mapped_column(DateTime(timezone=True), server_default=func.now())

    owner = relationship("User", back_populates="notes")
