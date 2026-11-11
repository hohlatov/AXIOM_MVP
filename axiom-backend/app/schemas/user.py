import uuid

from pydantic import BaseModel, EmailStr, Field, field_validator


class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    grade: int | None = None
    # Регистрирует родитель («Я родитель», growth-features A7): его почта — для еженедельного отчёта, с подтверждением
    parent_email: EmailStr | None = None
    parental_consent: bool = Field(
        description="Согласие родителя/законного представителя на обработку персональных данных "
                    "несовершеннолетнего (152-ФЗ). Обязательно — должно быть true."
    )

    @field_validator("parental_consent")
    @classmethod
    def consent_must_be_given(cls, v: bool) -> bool:
        if not v:
            raise ValueError(
                "Для регистрации требуется согласие родителя/законного представителя "
                "на обработку персональных данных"
            )
        return v


DELETE_CONFIRMATION = "УДАЛИТЬ"


class AccountDeleteIn(BaseModel):
    """Удаление аккаунта: защитное слово обязательно всем, пароль — тем, у кого он есть."""
    confirm: str = Field(max_length=32)
    password: str | None = Field(default=None, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr | None
    grade: int | None
    parental_consent_given: bool
    consent_version: str | None = None   # редакция /consent, с которой согласились (None — до публикации)
    has_password: bool = False   # вход через VK без пароля: при удалении аккаунта пароль не спрашиваем
    staff_role: str | None = None   # owner | team | viewer — фронтенд показывает ссылку «Админка»; ученику None
    experiment_group: str = "full"   # full | control — control: интерфейс прячет помощника, подсказки и пояснения

    class Config:
        from_attributes = True


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(min_length=8)
