from fastapi import FastAPI, Depends, HTTPException, status, BackgroundTasks
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from sqlalchemy.future import select
from typing import List, Annotated, AsyncGenerator
from passlib.context import CryptContext
from jose import jwt, JWTError
from database import AsyncSessionLocal, engine, Base
from models import User, Doctor, Patient
from schemas import UserCreate, UserOut, DoctorOut, PatientOut
from datetime import datetime, timedelta


app = FastAPI()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

SECRET_KEY = "your-super-secret-key"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

async def get_db() -> AsyncGenerator[Session, None]:
    async with AsyncSessionLocal() as session:
        yield session

def get_password_hash(password):
    return pwd_context.hash(password)

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    
    user = (await db.execute(select(User).filter(User.username == username))).scalar_one_or_none()
    
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user

def send_welcome_email(username: str):
    print(f"Sending a welcome email to {username} in the background...")

@app.post("/token", tags=["auth"])
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = (await db.execute(select(User).filter(User.username == form_data.username))).scalar_one_or_none()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username, "role": user.role}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


@app.post("/register", response_model=UserOut)
async def register_user(background_tasks: BackgroundTasks, user_in: UserCreate, db: Session = Depends(get_db)):
    
    existing_user = await db.execute(select(User).filter(User.username == user_in.username))
    if existing_user.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Username already registered")
    
    hashed_password = get_password_hash(user_in.password)
    new_user = User(username=user_in.username, password_hash=hashed_password, role=user_in.role)
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    
    
    background_tasks.add_task(send_welcome_email, new_user.username)

    return new_user

@app.get("/patients", response_model=List[PatientOut], tags=["patients"])
async def get_patients(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user.role != 'doctor':
        raise HTTPException(status_code=403, detail="Permission denied")
    patients = (await db.execute(select(Patient))).scalars().all()
    return patients

@app.get("/doctors", response_model=List[DoctorOut], tags=["doctors"])
async def get_doctors(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user.role != 'patient':
        raise HTTPException(status_code=403, detail="Permission denied")
    doctors = (await db.execute(select(Doctor))).scalars().all()
    return doctors


@app.on_event("startup")
async def startup_event():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)