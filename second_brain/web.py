"""Canonical web application, also available with python -m second_brain.web."""
from __future__ import annotations

import os
from typing import Literal

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse

from second_brain import __version__
from second_brain.build_info import BuildInfoUnavailable, build_info
from second_brain.console import render_console
from second_brain.evidence_console import render_evidence
from second_brain.evidence_graph import EvidenceGraphError, SCHEMA as GRAPH_SCHEMA, evidence_snapshot
from second_brain.hybrid import RetrievalBoundaryError
from second_brain.routes_legacy import router as legacy_router
from second_brain.routes_operational import router as operational_router
from second_brain.routes_refinement import router as refinement_router
from second_brain.web_contracts import QueryRequest
from second_brain.workbench import query_bundle, readiness

app = FastAPI(title="SZL Second Brain", version=__version__, docs_url=None, redoc_url=None,
              description="Public handles-only retrieval, Python console and review-required frontier memory.")
app.include_router(legacy_router)
app.include_router(operational_router)
app.include_router(refinement_router)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Return locations/types only; don't reflect arbitrary malformed request data.
    errors = [{"loc": e["loc"], "type": e["type"]} for e in exc.errors()]
    body_error = any(e["loc"] and e["loc"][0] == "body" for e in errors)
    return JSONResponse({"state": "UNAVAILABLE", "error": "Invalid request", "details": errors},
                        status_code=400 if body_error else 422)


@app.exception_handler(RetrievalBoundaryError)
async def retrieval_boundary(request: Request, exc: RetrievalBoundaryError) -> JSONResponse:
    return JSONResponse({"state": "BLOCKED", "ready": False, "handles": [],
                         "reason": type(exc).__name__}, status_code=422)


@app.get("/healthz")
def healthz() -> dict:
    """Platform liveness for the canonical Python web application."""
    return {"status": "ok", "service": "szl-second-brain", "version": __version__}


@app.get("/api/v1/build-info")
def build_info_api() -> JSONResponse:
    """Expose explicit source identity without implying deploy readiness."""
    try:
        payload = build_info()
    except BuildInfoUnavailable:
        payload = {
            "schema": "szl.second-brain.build-info/v1",
            "state": "UNAVAILABLE",
            "runtime_authority": "OBSERVATION_ONLY",
            "provider_deployment_authorized": False,
        }
        return JSONResponse(payload, status_code=503, headers={"Cache-Control": "no-store"})
    return JSONResponse(payload, status_code=200, headers={"Cache-Control": "no-store"})


@app.get("/readyz")
def readyz() -> JSONResponse:
    payload = readiness()
    return JSONResponse(payload, status_code=200 if payload["ready"] else 503,
                        headers={"Cache-Control": "no-store"})


@app.get("/api/v1/query")
def query_get(q: str = Query("", max_length=2000), k: int = Query(6, ge=1, le=12)) -> JSONResponse:
    return _query_response(q.strip(), k)


@app.post("/api/v1/query")
def query_post(body: QueryRequest) -> JSONResponse:
    return _query_response(body.query, body.k)


def _query_response(q: str, k: int) -> JSONResponse:
    bundle = query_bundle(q, k)
    return JSONResponse(bundle, status_code=503 if bundle["retrieve"]["state"] == "UNAVAILABLE" else 200,
                        headers={"Cache-Control": "no-store"})


@app.get("/lutar", response_class=HTMLResponse)
def lutar_console(scenario: Literal["observed", "withhold-source"] = Query("observed")) -> HTMLResponse:
    from second_brain.lutar_lineage import lutar_lineage
    from second_brain.lineage_console import render_lineage
    payload = lutar_lineage(scenario=scenario)
    return HTMLResponse(render_lineage(payload),
                        status_code=200 if payload["observed_reference_ready"] else 503,
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                 "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'self'"})


@app.get("/", response_class=HTMLResponse)
def console(q: str = Query("", max_length=2000), k: int = Query(6, ge=1, le=12)) -> HTMLResponse:
    status = readiness()
    bundle, error = None, None
    try:
        if q.strip():
            bundle = query_bundle(q.strip(), k)
    except RetrievalBoundaryError as exc:
        error = type(exc).__name__
    return HTMLResponse(render_console(q, k, status, bundle, error),
                        status_code=422 if error else 200,
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                 "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'self'"})



@app.get("/api/v1/evidence-graph")
def evidence_graph_api(q: str = Query("Lutar invariants", max_length=2000),
                       k: int = Query(6, ge=1, le=12)) -> JSONResponse:
    try:
        value = evidence_snapshot(q, k)
    except EvidenceGraphError:
        value = {"schema": GRAPH_SCHEMA, "state": "UNAVAILABLE", "ready": False,
                 "nodes": [], "edges": [], "execution_authority": "NONE",
                 "reason": "LOCAL_EVIDENCE_CONTRACT_UNAVAILABLE"}
    return JSONResponse(value, status_code=200 if value["ready"] else 503,
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@app.get("/evidence", response_class=HTMLResponse)
def evidence_graph_page(q: str = Query("Lutar invariants", max_length=2000),
                        k: int = Query(6, ge=1, le=12)) -> HTMLResponse:
    snapshot, error = None, None
    try:
        snapshot = evidence_snapshot(q, k)
    except (EvidenceGraphError, RetrievalBoundaryError):
        error = "LOCAL_EVIDENCE_CONTRACT_UNAVAILABLE"
    return HTMLResponse(render_evidence(q, k, snapshot, error),
                        status_code=200 if snapshot and snapshot["ready"] else 503,
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                 "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'self'"})


def main() -> None:
    import uvicorn
    uvicorn.run("second_brain.web:app", host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", os.environ.get("SECOND_BRAIN_PORT", "8101"))))


if __name__ == "__main__":
    main()
