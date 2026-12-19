from datetime import date
from enum import StrEnum
import pycountry
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Country = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Z]{2}$")
]
TestRule = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
Result = Literal["passed", "failed", "not_started", "unknown"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Source(Model):
    source: Text
    confidence: float = Field(ge=0, le=1)


class Product(Model):
    project_name: Text | None = None
    product_category: Text | None = None
    product_name: Text
    origin: Country | None = None
    hs_confirmed: bool = False
    destination: Country
    hs_code: str | None = Field(
        None, pattern=r"^[0-9]{6}$", description="上游提供的六位 HS 候选码，保留前导零"
    )
    voltage: float | None = Field(None, gt=0, le=100000)
    power: float | None = Field(None, gt=0, le=1000000)
    capacity_l: float | None = Field(None, gt=0, le=10000)
    materials: list[Text] = Field(default_factory=list, max_length=100)
    function: Text | None = None
    structure: Text | None = None
    electric: bool | None = None
    supply: Literal["AC", "DC"] | None = None
    food_contact: bool | None = None
    contact_material: Text | None = None
    material_composition: Text | None = None
    wireless: bool | None = None
    packaged: bool | None = None
    eu_operator: Text | None = None
    packaging_registered: bool | None = None
    weee_registered: bool | None = None
    test_results: dict[TestRule, Result] = Field(default_factory=dict)
    sales_channel: Text | None = None
    launch_period_days: int = Field(90, ge=1, le=3650)
    planning_date: date = Field(default_factory=date.today)
    provenance: dict[str, Source] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def project_fields(cls, values):
        # Existing clients send product_name. A project title alone is not a product.
        if (
            isinstance(values, dict)
            and "product_name" not in values
            and values.get("project_name")
            and values.get("product_category")
        ):
            return dict(values, product_name=values["product_category"])
        return values

    @model_validator(mode="after")
    def consistent(self):
        if self.destination != "EU" and not pycountry.countries.get(alpha_2=self.destination):
            raise ValueError("未知目标市场代码")
        if self.hs_confirmed and not self.hs_code:
            raise ValueError("确认 HS 前请提供六位编码")
        if self.electric is False and (self.power or self.voltage or self.wireless):
            raise ValueError("非电气产品与电压、功率或无线功能冲突")
        if set(self.provenance) - (set(type(self).model_fields) - {"provenance"}):
            raise ValueError("来源必须指向产品字段")
        if not date(2000, 1, 1) <= self.planning_date <= date(2100, 12, 31):
            raise ValueError("规划日期须介于 2000 至 2100 年")
        return self


class Status(StrEnum):
    FAILED = "已确认不符合"
    UNKNOWN = "信息不足"
    PENDING = "尚未完成"
    MET = "初步满足"
    EXCLUDED = "当前不适用"


class Replay(Model):
    event: Literal["A", "B", "C", "withdrawal"]
    remaining_days: int = Field(180, ge=0, le=3650)
    purchase_in_days: int = Field(30, ge=0, le=3650)
    stock_days: int = Field(180, ge=0, le=3650)
    procurement_buffer_days: int = Field(3, ge=0, le=365)
    affected_batch: bool = True
    transition_exempt: bool = False
    customs_value_eur: float = Field(20, ge=0, le=1e9)
    extra_rate_points: float = Field(10, ge=0, le=100)
    withdraw_event: Literal["A", "B", "C"] = "A"
