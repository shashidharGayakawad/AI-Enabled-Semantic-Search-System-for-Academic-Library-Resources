from sqlalchemy.orm import Session
from . import models, schemas, embeddings
from .auth import get_password_hash
from sqlalchemy import text

def create_note(db: Session, note: schemas.NoteCreate, user_id: int):
    embedding = embeddings.get_embedding(note.content)
    db_note = models.Note(
        title=note.title,
        content=note.content,
        user_id=user_id,
        embedding=embedding
    )
    db.add(db_note)
    db.commit()
    db.refresh(db_note)
    return db_note

def get_notes(db: Session, skip: int = 0, limit: int = 100):
    return db.query(models.Note).offset(skip).limit(limit).all()

def search_notes(db: Session, query: str, limit: int = 5):
    query_embedding = embeddings.get_embedding(query)
    
    # Hybrid search: cosine similarity
    # 1 - (embedding <=> query_embedding) gives cosine similarity
    results = db.query(
        models.Note,
        (1 - models.Note.embedding.cosine_distance(query_embedding)).label("similarity")
    ).order_by(
        models.Note.embedding.cosine_distance(query_embedding)
    ).limit(limit).all()
    
    return results

def get_user_by_email(db: Session, email: str):
    return db.query(models.User).filter(models.User.email == email).first()

def create_user(db: Session, user: schemas.UserCreate):
    hashed_password = get_password_hash(user.password)
    db_user = models.User(
        email=user.email, 
        name=user.name, 
        password_hash=hashed_password
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user
