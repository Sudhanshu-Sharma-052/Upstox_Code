import re
from pydantic import BaseModel, EmailStr, Field, field_validator


class SignupRequest(BaseModel):

    upstox_user_id: str = Field(
        min_length=1,
        max_length=255
    )

    first_name: str = Field(
        min_length=1,
        max_length=100
    )

    last_name: str = Field(
        min_length=1,
        max_length=100
    )

    email: EmailStr

    upstox_api_key: str = Field(
        min_length=1,
        max_length=255
    )

    upstox_api_secret: str = Field(
        min_length=1,
        max_length=500
    )

    password: str = Field(
        min_length=1,
        max_length=255
    )

    @field_validator(
        "upstox_user_id",
        "first_name",
        "last_name",
        "upstox_api_key",
        "upstox_api_secret",
        "password"
    )
    @classmethod
    def validate_not_empty(cls, value: str) -> str:

        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty")

        return value

    @field_validator("upstox_api_key")
    @classmethod
    def validate_api_key(cls, value: str) -> str:

        value = value.strip()

        # Reject Swagger placeholders
        if value.lower() in {
            "string",
            "your_upstox_api_key",
            "your_api_key",
            "test"
        }:
            raise ValueError(
                "Enter the actual Upstox API key, not a placeholder"
            )

        # Validate UUID-style API key format
        pattern = (
            r"^[0-9a-fA-F]{8}-"
            r"[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{12}$"
        )

        if not re.fullmatch(pattern, value):
            raise ValueError(
                "Invalid Upstox API key format. Enter the API key from your Upstox Developer App"
            )

        return value

    @field_validator("upstox_api_secret")
    @classmethod
    def validate_api_secret(cls, value: str) -> str:

        value = value.strip()

        # Reject Swagger placeholders
        if value.lower() in {
            "string",
            "your_upstox_api_secret",
            "your_api_secret",
            "test"
        }:
            raise ValueError(
                "Enter the actual Upstox API secret, not a placeholder"
            )

        if len(value) < 8:
            raise ValueError(
                "Upstox API secret is too short"
            )

        return value


class UserCredentialsCreate(BaseModel):

    upstox_user_id: str = Field(
        min_length=1,
        max_length=255
    )

    upstox_api_key: str = Field(
        min_length=1,
        max_length=255
    )

    upstox_api_secret: str = Field(
        min_length=1,
        max_length=500
    )

    @field_validator("upstox_user_id")
    @classmethod
    def validate_upstox_user_id(cls, value: str) -> str:

        value = value.strip()

        if not value:
            raise ValueError("Upstox User ID cannot be empty")

        return value

    @field_validator("upstox_api_key")
    @classmethod
    def validate_api_key(cls, value: str) -> str:

        value = value.strip()

        if value.lower() in {
            "string",
            "your_upstox_api_key",
            "your_api_key",
            "test"
        }:
            raise ValueError(
                "Enter the actual Upstox API key, not a placeholder"
            )

        pattern = (
            r"^[0-9a-fA-F]{8}-"
            r"[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{12}$"
        )

        if not re.fullmatch(pattern, value):
            raise ValueError(
                "Invalid Upstox API key format. Enter the API key from your Upstox Developer App"
            )

        return value

    @field_validator("upstox_api_secret")
    @classmethod
    def validate_api_secret(cls, value: str) -> str:

        value = value.strip()

        if value.lower() in {
            "string",
            "your_upstox_api_secret",
            "your_api_secret",
            "test"
        }:
            raise ValueError(
                "Enter the actual Upstox API secret, not a placeholder"
            )

        if len(value) < 8:
            raise ValueError(
                "Upstox API secret is too short"
            )

        return value


class UserCredentialsResponse(BaseModel):

    success: bool
    message: str


class UpstoxLoginRequest(BaseModel):

    upstox_user_id: str = Field(
        min_length=1,
        max_length=255
    )

    password: str = Field(
        min_length=1,
        max_length=255
    )

    @field_validator(
        "upstox_user_id",
        "password"
    )
    @classmethod
    def validate_not_empty(cls, value: str) -> str:

        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty")

        return value


class ForgotPasswordRequest(BaseModel):

    upstox_user_id: str = Field(
        min_length=1,
        max_length=255
    )

    email: EmailStr

    new_password: str = Field(
        min_length=1,
        max_length=255
    )

    @field_validator("upstox_user_id", "new_password")
    @classmethod
    def validate_not_empty(cls, value: str) -> str:

        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty")

        return value
