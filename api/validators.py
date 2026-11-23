from fastapi import FastAPI, APIRouter, Request, HTTPException
from fastapi.responses import PlainTextResponse

from services.backend_validators_registry import discover_validators_with_metadata
from services.frontend_validators_registry import fetch_frontend_validators, fetch_frontend_validator_source, fetch_frontend_base_validators_source

from schemas.validators import DatasetGroupValidationRequest, ValidatorDetail, ValidatorType, DataItem, DatasetValidationRequest
from core.config import settings
from middlewares.metrics_middleware import VALIDATION_RESULTS, VALIDATION_ITEMS, VALIDATION_ERRORS, VALIDATION_DURATION
from typing import Any
from validators.base_geval_validator import DynamicGEvalValidator, request_headers_vars
from validators.gate7_automatic_quality_grading.geval_rubric_validator import GEvalRubricValidator as DynamicRubricEvalValidator
import asyncio
import time
import structlog

logger = structlog.get_logger().bind(module=__name__)

router = APIRouter()

async def init_validators(app: FastAPI):
    # Discover and store validators in app.state
    validators = discover_validators_with_metadata()
    app.state.public_backend_validators_details = [detail for _, detail in validators if "mock" not in detail.tags]
    app.state.backend_validators_dict = {
        detail.source: cls for cls, detail in validators
    }
    # warm-up
    logger.info("frontend_validators_warmup_started", validator_provider=settings.provider_name)
    await fetch_frontend_validators(settings.provider_name)

async def get_list_dataset_validators(request_: Request):
    frontend_validators = await fetch_frontend_validators(settings.provider_name)
    return frontend_validators + request_.app.state.public_backend_validators_details

# === Endpoints ===
@router.get("/list", response_model=list[ValidatorDetail])
async def list_dataset_validators(request_: Request):
    return await get_list_dataset_validators(request_)

@router.get("/info/{source:path}", response_model=ValidatorDetail)
async def get_validator_detail(source: str, request_: Request):
    all_validators = await get_list_dataset_validators(request_)
    for validator in all_validators:
        if validator.source == source:
            return validator
    raise HTTPException(status_code=404, detail="Validator not found")

@router.get("/raw/base")
async def get_base_validators_source(request_: Request):
    return await fetch_frontend_base_validators_source(settings.provider_name)

@router.get("/raw/{source:path}", response_class=PlainTextResponse)
async def get_validator_source(source: str, request_: Request):
    all_validators = await get_list_dataset_validators(request_)
    for validator in all_validators:
        if validator.source == source:
            if validator.type == ValidatorType.dataset_frontend:
                return await fetch_frontend_validator_source(source, settings.provider_name)
            if validator.type == ValidatorType.dataset_backend:
                return await fetch_frontend_validator_source(source, "backend")
    raise HTTPException(status_code=404, detail="Validator not found")

async def _validate(gates: list[str], dataset: list[DataItem], options: dict[str, Any], request_: Request):
    proxy_request_headers(request_)
    unknown = [g for g in gates if g not in request_.app.state.backend_validators_dict]
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown gates requested: {', '.join(unknown)}"
        )

    raw_dataset = [item.model_dump() if hasattr(item, "model_dump") else item.dict() for item in dataset]

    async def _run_gate(gate: str):
        start = time.time()
        validator = request_.app.state.backend_validators_dict[gate](options)
        result = await validator.validate(raw_dataset)
        VALIDATION_DURATION.labels(gate=gate).observe(time.time() - start)
        VALIDATION_ITEMS.labels(gate=gate).inc(len(raw_dataset))
        status = result.get("status", "failed")
        VALIDATION_RESULTS.labels(gate=gate, status=status).inc()
        if status == "failed" and isinstance(result.get("errors"), list):
            for err in result["errors"]:
                code = err.get("code", "unspecified") if isinstance(err, dict) else "unspecified"
                VALIDATION_ERRORS.labels(gate=gate, code=code).inc()
        return result

    results = await asyncio.gather(*(_run_gate(g) for g in gates))

    all_errors = []
    all_info = []
    for gate, result in zip(gates, results):
        logger.debug("gate_result", validation_gate=gate, gate_status=result.get("status"))
        if result["status"] == "failed":
            all_errors.extend(result["errors"])
        if "info" in result:
            all_info.extend(result["info"])
    logger.debug("dataset_validated", error_count=len(all_errors))
    response = {
        "status": "ok" if not all_errors else "failed",
        "validated_gates": gates,
        "errors": all_errors,
    }
    if all_info:
        response["info"] = all_info
    return response

def proxy_request_headers(request: Request):
    headers = {
        "X-Group-ID": request.headers.get("X-Group-ID", "checkr/validators"),
        "X-Agent-Name": request.headers.get("X-Agent-Name", settings.x_agent_name),
    }
    request_id = request.headers.get("X-Request-ID")
    if request_id:
        headers["X-Request-ID"] = request_id
    request_headers_vars.set(headers)

@router.post("/validate/{source:path}")
async def validate_dataset(source: str, request: DatasetValidationRequest, request_: Request):
    return await _validate([source], request.dataset, request.options, request_)

@router.post("/validate")
async def validate_dataset_on_several_gates(request: DatasetGroupValidationRequest, request_: Request):
    return await _validate(request.gates, request.dataset, request.options, request_)

@router.post("/submit")
async def submit(request: Request):
    body = await request.json()
    logger.debug("submit_received")  # not the body: it is user data
    return {"status": "received"}

@router.post("/g-eval")
async def g_eval_handler(req: DatasetValidationRequest, request_: Request):
    proxy_request_headers(request_)
    validator = DynamicGEvalValidator(options=req.options)
    return {"status": "passed" if not (errors := await validator._validate(req.dataset)) else "failed", "errors": [e.model_dump() for e in errors]}

@router.post("/rubric-eval")
async def rubric_eval_handler(req: DatasetValidationRequest, request_: Request):
    proxy_request_headers(request_)
    validator = DynamicRubricEvalValidator(options=req.options)
    errors = await validator._validate(req.dataset)
    failures = [e for e in errors if e.severity == "error"]
    info = [e for e in errors if e.severity == "info"]
    response: dict = {
        "status": "passed" if not failures else "failed",
        "errors": [e.model_dump() for e in failures],
    }
    if info:
        response["info"] = [e.model_dump() for e in info]
    return response
