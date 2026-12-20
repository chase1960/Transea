"""Expose the embedded compliance controls through company-owned assessments."""
import os
import time
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from hegui.backend import collection, decisions, extraction, main, model_log, risk_center, strategy

from .api_contract import Company, Input
from .store import db, get, save

router = APIRouter(prefix="/api/{company}/compliance/{evaluation}/review")


def assessment_id(company: Company, evaluation: str):
    with db() as conn:
        item = get(conn, evaluation, company, "assessment")
    if not item:
        raise HTTPException(404, "合规评估不存在")
    return item["report"]["id"]


Project = Annotated[str, Depends(assessment_id)]


class Approval(Input):
    approved: Literal[True]


class Answers(Approval):
    answers: dict


class Extract(Approval):
    documents: extraction.Input


def record(company, report):
    item = jsonable_encoder(report)
    key = uuid4().hex
    data = {"id": key, "market": item["product"]["destination"], "report": item}
    with db(write=True) as conn:
        save(conn, key, company, "assessment", data, time.time())
    return item


@router.get("")
def current(project: Project):
    return main.read(project)


@router.put("/tasks/{task_id}")
def progress(project: Project, task_id: str, spec: main.TaskProgress):
    return main.mark_task(project, task_id, spec)


@router.post("/answers")
def answer(company: Company, project: Project, spec: Answers):
    # The price selected in the workspace fixes the country of the assessment.
    if "destination" in spec.answers and spec.answers["destination"] != main.read(project)["product"]["destination"]:
        raise HTTPException(422, "请先切换市场报价，再为该市场创建评估")
    return record(company, main.answer(project, spec.answers))


@router.post("/reassess")
def reassess(company: Company, project: Project, spec: Approval):
    return record(company, main.reassess(project))


@router.post("/extract")
def extract(project: Project, spec: Extract):
    return extraction.extract(project, spec.documents)


@router.post("/verify-checks")
def verify_checks(project: Project, spec: Approval):
    return main.verify_checks(project)


@router.get("/versions")
def versions(project: Project):
    return main.versions(project)


@router.get("/versions/{number}")
def version(project: Project, number: int):
    return main.get_version(project, number)


@router.post("/versions/{number}/restore")
def restore(project: Project, number: int, spec: decisions.Restore):
    return decisions.restore(project, number, spec)


@router.get("/model-calls")
def calls(project: Project):
    return model_log.history(project)


@router.get("/model-calls/{number}")
def call(project: Project, number: int):
    return model_log.detail(project, number)


@router.get("/decisions")
def history(project: Project):
    return decisions.decisions(project)


@router.post("/risk-center")
def analyze(project: Project, spec: Approval):
    return risk_center.generate(project)


@router.put("/monitoring")
def monitoring(project: Project, spec: strategy.Toggle):
    return strategy.toggle(project, spec)


@router.get("/schedule")
def schedule(project: Project):
    state = collection.status()
    projects = state.pop("results", {}).get("projects", {})
    state["enabled"] = os.getenv("TRANSEA_HEGUI_AUTO_COLLECT") == "1"
    state["results"] = {"projects": {project: projects.get(project)}}
    return state
