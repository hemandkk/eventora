from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class BankDetails(BaseModel):
    account_name: str = Field(default="", max_length=160)
    account_number: str = Field(default="", max_length=40)
    ifsc: str = Field(default="", max_length=20)
    bank_name: str = Field(default="", max_length=160)


class RazorpayWrite(BaseModel):
    mode: Literal["test", "live"] = "test"
    key_id: str = Field(min_length=8, max_length=120)
    # Blank secrets keep the stored value.
    key_secret: str | None = Field(default=None, max_length=200)
    webhook_secret: str | None = Field(default=None, max_length=200)
    is_active: bool = True


class PaymentSettingsWrite(BaseModel):
    enabled_methods: list[Literal["razorpay", "upi", "bank_transfer", "cash"]] = []
    upi_id: str | None = Field(default=None, max_length=120, pattern=r"^$|^[\w.\-]+@[\w.\-]+$")
    upi_payee_name: str | None = Field(default=None, max_length=160)
    bank: BankDetails | None = None
    instructions: str | None = Field(default=None, max_length=1000)
    razorpay: RazorpayWrite | None = None


class CheckoutRequest(BaseModel):
    method: Literal["razorpay", "upi", "bank_transfer", "cash"]
    reference: str | None = Field(default=None, max_length=160)
    note: str | None = Field(default=None, max_length=500)


class RazorpayVerify(BaseModel):
    razorpay_order_id: str = Field(max_length=120)
    razorpay_payment_id: str = Field(max_length=120)
    razorpay_signature: str = Field(max_length=200)


class RecordPayment(BaseModel):
    registration_id: UUID
    method: Literal["manual", "cash", "upi", "bank_transfer"]
    reference: str | None = Field(default=None, max_length=160)
    note: str | None = Field(default=None, max_length=500)


class RejectPayment(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class RefundRequest(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    reason: str = Field(min_length=3, max_length=500)
    cancel_registration: bool = False
