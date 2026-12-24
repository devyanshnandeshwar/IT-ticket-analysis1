from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .taxonomy import load_taxonomy


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class TicketInput(Input):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=8000)
    business_context: str = Field(default='', max_length=2000)
    application: str = Field(default='', max_length=100)
    application_version: str = Field(default='', max_length=50)
    environment: str = Field(default='', max_length=100)
    assignment_group: str = Field(default='', max_length=100)
    impact: Literal['high', 'medium', 'low'] | None = None
    urgency: Literal['high', 'medium', 'low'] | None = None
    handling_mode: Literal['manual', 'assisted'] = 'assisted'

    category_hint: str = Field(default='', max_length=100)

    @field_validator('category_hint')
    @classmethod
    def supported_category(cls, value):
        if value and not any(row['category'] == value for row in load_taxonomy()['labels']):
            raise ValueError('Unsupported category hint')
        return value


class Filters(Input):
    application: str = Field(default='', max_length=100)
    category: str = Field(default='', max_length=100)
    environment: str = Field(default='', max_length=100)
    status: str = Field(default='', max_length=100)
    assignment_group: str = Field(default='', max_length=100)
    date_from: date | None = None
    date_to: date | None = None

    @model_validator(mode='after')
    def ordered_dates(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError('date_from must precede date_to')
        return self


class AnalyzeInput(Input):
    filters: Filters = Field(default_factory=Filters)
    diagnostic_answers: dict[str, Literal['yes', 'no', 'unknown']] = Field(default_factory=dict, max_length=20)


class ContextInput(Input):
    business_context: str = Field(default='', max_length=2000)
    application: str = Field(default='', max_length=100)
    application_version: str = Field(default='', max_length=50)
    environment: str = Field(default='', max_length=100)
    impact: Literal['high', 'medium', 'low'] | None = None
    urgency: Literal['high', 'medium', 'low'] | None = None


class FeedbackInput(Input):
    target_type: Literal['classification', 'match', 'path']
    target_id: str = Field(min_length=1, max_length=100)
    verdict: Literal['useful', 'incorrect', 'unresolved']
    comment: str = Field(default='', max_length=2000)


class OutcomeInput(Input):
    event: Literal['resolved', 'reopened']
    verification_note: str = Field(min_length=10, max_length=2000)
    simulated: bool = True


class ClassificationReviewInput(Input):
    decision: Literal['confirmed', 'corrected', 'needs_information']
    category: str = Field(default='', max_length=100)
    subcategory: str = Field(default='', max_length=100)
    note: str = Field(min_length=5, max_length=2000)
