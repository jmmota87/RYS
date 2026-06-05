from fastapi import FastAPI, APIRouter, HTTPException, status
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


ALLOWED_CANDIDATE_STATUSES = {
    "SERVICIO MEDICO",
    "PENDIENTE",
    "PROCESO",
    "INDUCCION",
    "GARANTIA",
    "ENTREVISTA",
    "CONTRATADO",
    "RECHAZADO RH",
    "RECHAZADO SM",
    "ABANDONO INDUCCION",
    "APTO",
    "ESPERA",
}


def validate_candidate_status(value: Optional[str]) -> None:
    if value is not None and value not in ALLOWED_CANDIDATE_STATUSES:
        raise HTTPException(status_code=422, detail="Estado de candidato no permitido")


class CandidateBase(BaseModel):
    full_name: str
    phone_primary: str
    phone_secondary: str
    status: str = "PENDIENTE"


class CandidateCreate(CandidateBase):
    pass


class CandidateUpdate(BaseModel):
    full_name: Optional[str] = None
    phone_primary: Optional[str] = None
    phone_secondary: Optional[str] = None
    status: Optional[str] = None


class Candidate(CandidateBase):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    order_ids: List[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=now_iso)


class ClientBase(BaseModel):
    identification: str
    name: str
    warranty_period: str
    payment: str


class ClientCreate(ClientBase):
    pass


class ClientUpdate(BaseModel):
    identification: Optional[str] = None
    name: Optional[str] = None
    warranty_period: Optional[str] = None
    payment: Optional[str] = None


class ClientRecord(ClientBase):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = Field(default_factory=now_iso)


class RecruiterBase(BaseModel):
    full_name: str
    phone: str
    email: str
    active: bool = True


class RecruiterCreate(RecruiterBase):
    pass


class RecruiterUpdate(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    active: Optional[bool] = None


class Recruiter(RecruiterBase):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = Field(default_factory=now_iso)


class WorkOrderBase(BaseModel):
    client_id: str
    role_title: str
    people_count: int = Field(gt=0)
    start_date: str
    primary_recruiter_id: Optional[str] = None


class WorkOrderCreate(WorkOrderBase):
    pass


class WorkOrderUpdate(BaseModel):
    client_id: Optional[str] = None
    role_title: Optional[str] = None
    people_count: Optional[int] = None
    start_date: Optional[str] = None
    primary_recruiter_id: Optional[str] = None


class WorkOrder(WorkOrderBase):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    candidate_ids: List[str] = Field(default_factory=list)
    recruiter_ids: List[str] = Field(default_factory=list)
    primary_recruiter_name: Optional[str] = None
    created_at: str = Field(default_factory=now_iso)


class LinkCandidateRequest(BaseModel):
    candidate_id: str


class LinkRecruiterRequest(BaseModel):
    recruiter_id: str
    make_primary: bool = False


class RecruiterStats(BaseModel):
    recruiter: Recruiter
    assigned_orders: int
    primary_orders: int
    required_people: int
    covered_positions: int
    pending_positions: int
    hired_candidates: int
    candidates_by_status: dict[str, int]


class DashboardSummary(BaseModel):
    total_candidates: int
    total_clients: int
    total_orders: int
    hired_candidates: int
    open_positions: int
    recent_candidates: List[Candidate]
    recent_orders: List[WorkOrder]

# Add your routes to the router instead of directly to app
@api_router.get("/")
async def root():
    return {"message": "Sistema de reclutamiento operativo"}


async def get_client_or_404(client_id: str) -> dict:
    client_doc = await db.clients.find_one({"id": client_id}, {"_id": 0})
    if not client_doc:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return client_doc


async def get_order_or_404(order_id: str) -> dict:
    order_doc = await db.work_orders.find_one({"id": order_id}, {"_id": 0})
    if not order_doc:
        raise HTTPException(status_code=404, detail="Orden de trabajo no encontrada")
    return order_doc


async def get_candidate_or_404(candidate_id: str) -> dict:
    candidate_doc = await db.candidates.find_one({"id": candidate_id}, {"_id": 0})
    if not candidate_doc:
        raise HTTPException(status_code=404, detail="Candidato no encontrado")
    return candidate_doc


async def get_recruiter_or_404(recruiter_id: str) -> dict:
    recruiter_doc = await db.recruiters.find_one({"id": recruiter_id}, {"_id": 0})
    if not recruiter_doc:
        raise HTTPException(status_code=404, detail="Reclutador no encontrado")
    return recruiter_doc


async def validate_recruiter_assignment(primary_recruiter_id: Optional[str]) -> tuple[list[str], Optional[str]]:
    if not primary_recruiter_id:
        return [], None
    recruiter_doc = await get_recruiter_or_404(primary_recruiter_id)
    return [primary_recruiter_id], recruiter_doc["full_name"]


@api_router.get("/dashboard", response_model=DashboardSummary)
async def get_dashboard():
    candidates = await db.candidates.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    clients = await db.clients.find({}, {"_id": 0}).to_list(1000)
    orders = await db.work_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    assigned_slots = sum(len(order.get("candidate_ids", [])) for order in orders)
    total_slots = sum(order.get("people_count", 0) for order in orders)
    return DashboardSummary(
        total_candidates=len(candidates),
        total_clients=len(clients),
        total_orders=len(orders),
        hired_candidates=sum(1 for candidate in candidates if candidate.get("status") == "CONTRATADO"),
        open_positions=max(total_slots - assigned_slots, 0),
        recent_candidates=candidates[:5],
        recent_orders=orders[:5],
    )


@api_router.post("/candidates", response_model=Candidate, status_code=status.HTTP_201_CREATED)
async def create_candidate(payload: CandidateCreate):
    validate_candidate_status(payload.status)
    candidate = Candidate(**payload.model_dump())
    await db.candidates.insert_one(candidate.model_dump())
    return candidate


@api_router.get("/candidates", response_model=List[Candidate])
async def list_candidates():
    return await db.candidates.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api_router.put("/candidates/{candidate_id}", response_model=Candidate)
async def update_candidate(candidate_id: str, payload: CandidateUpdate):
    await get_candidate_or_404(candidate_id)
    updates = {key: value for key, value in payload.model_dump().items() if value is not None}
    validate_candidate_status(updates.get("status"))
    if updates:
        await db.candidates.update_one({"id": candidate_id}, {"$set": updates})
    updated = await db.candidates.find_one({"id": candidate_id}, {"_id": 0})
    return updated


@api_router.delete("/candidates/{candidate_id}")
async def delete_candidate(candidate_id: str):
    await get_candidate_or_404(candidate_id)
    await db.candidates.delete_one({"id": candidate_id})
    await db.work_orders.update_many({}, {"$pull": {"candidate_ids": candidate_id}})
    return {"message": "Candidato eliminado"}


@api_router.post("/clients", response_model=ClientRecord, status_code=status.HTTP_201_CREATED)
async def create_client(payload: ClientCreate):
    client_record = ClientRecord(**payload.model_dump())
    await db.clients.insert_one(client_record.model_dump())
    return client_record


@api_router.get("/clients", response_model=List[ClientRecord])
async def list_clients():
    return await db.clients.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api_router.put("/clients/{client_id}", response_model=ClientRecord)
async def update_client(client_id: str, payload: ClientUpdate):
    await get_client_or_404(client_id)
    updates = {key: value for key, value in payload.model_dump().items() if value is not None}
    if updates:
        await db.clients.update_one({"id": client_id}, {"$set": updates})
        if "name" in updates:
            await db.work_orders.update_many({"client_id": client_id}, {"$set": {"client_name": updates["name"]}})
    updated = await db.clients.find_one({"id": client_id}, {"_id": 0})
    return updated


@api_router.delete("/clients/{client_id}")
async def delete_client(client_id: str):
    await get_client_or_404(client_id)
    linked_orders = await db.work_orders.count_documents({"client_id": client_id})
    if linked_orders:
        raise HTTPException(status_code=409, detail="No se puede eliminar un cliente con órdenes vinculadas")
    await db.clients.delete_one({"id": client_id})
    return {"message": "Cliente eliminado"}


@api_router.post("/recruiters", response_model=Recruiter, status_code=status.HTTP_201_CREATED)
async def create_recruiter(payload: RecruiterCreate):
    recruiter = Recruiter(**payload.model_dump())
    await db.recruiters.insert_one(recruiter.model_dump())
    return recruiter


@api_router.get("/recruiters", response_model=List[Recruiter])
async def list_recruiters():
    return await db.recruiters.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api_router.put("/recruiters/{recruiter_id}", response_model=Recruiter)
async def update_recruiter(recruiter_id: str, payload: RecruiterUpdate):
    await get_recruiter_or_404(recruiter_id)
    updates = {key: value for key, value in payload.model_dump().items() if value is not None}
    if updates:
        await db.recruiters.update_one({"id": recruiter_id}, {"$set": updates})
        if "full_name" in updates:
            await db.work_orders.update_many({"primary_recruiter_id": recruiter_id}, {"$set": {"primary_recruiter_name": updates["full_name"]}})
    updated = await db.recruiters.find_one({"id": recruiter_id}, {"_id": 0})
    return updated


@api_router.delete("/recruiters/{recruiter_id}")
async def delete_recruiter(recruiter_id: str):
    await get_recruiter_or_404(recruiter_id)
    linked_orders = await db.work_orders.count_documents({"recruiter_ids": recruiter_id})
    if linked_orders:
        raise HTTPException(status_code=409, detail="No se puede eliminar un reclutador con órdenes vinculadas")
    await db.recruiters.delete_one({"id": recruiter_id})
    return {"message": "Reclutador eliminado"}


@api_router.get("/recruiters/stats", response_model=List[RecruiterStats])
async def get_recruiter_stats():
    recruiters = await db.recruiters.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    orders = await db.work_orders.find({}, {"_id": 0}).to_list(1000)
    candidates = await db.candidates.find({}, {"_id": 0}).to_list(1000)
    candidate_map = {candidate["id"]: candidate for candidate in candidates}
    stats = []
    for recruiter in recruiters:
        recruiter_orders = [order for order in orders if recruiter["id"] in order.get("recruiter_ids", [])]
        candidate_ids = {candidate_id for order in recruiter_orders for candidate_id in order.get("candidate_ids", [])}
        status_counts = {}
        for candidate_id in candidate_ids:
            candidate = candidate_map.get(candidate_id)
            if candidate:
                status_counts[candidate.get("status", "SIN ESTADO")] = status_counts.get(candidate.get("status", "SIN ESTADO"), 0) + 1
        required_people = sum(order.get("people_count", 0) for order in recruiter_orders)
        covered_positions = sum(min(len(order.get("candidate_ids", [])), order.get("people_count", 0)) for order in recruiter_orders)
        stats.append(RecruiterStats(
            recruiter=recruiter,
            assigned_orders=len(recruiter_orders),
            primary_orders=sum(1 for order in recruiter_orders if order.get("primary_recruiter_id") == recruiter["id"]),
            required_people=required_people,
            covered_positions=covered_positions,
            pending_positions=max(required_people - covered_positions, 0),
            hired_candidates=status_counts.get("CONTRATADO", 0),
            candidates_by_status=status_counts,
        ))
    return stats


@api_router.post("/work-orders", response_model=WorkOrder, status_code=status.HTTP_201_CREATED)
async def create_work_order(payload: WorkOrderCreate):
    client_doc = await get_client_or_404(payload.client_id)
    recruiter_ids, primary_recruiter_name = await validate_recruiter_assignment(payload.primary_recruiter_id)
    order = WorkOrder(**payload.model_dump(), client_name=client_doc["name"], recruiter_ids=recruiter_ids, primary_recruiter_name=primary_recruiter_name)
    await db.work_orders.insert_one(order.model_dump())
    return order


@api_router.get("/work-orders", response_model=List[WorkOrder])
async def list_work_orders():
    return await db.work_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api_router.put("/work-orders/{order_id}", response_model=WorkOrder)
async def update_work_order(order_id: str, payload: WorkOrderUpdate):
    await get_order_or_404(order_id)
    raw_updates = payload.model_dump(exclude_unset=True)
    updates = {key: value for key, value in raw_updates.items() if value is not None or key == "primary_recruiter_id"}
    if "client_id" in updates:
        client_doc = await get_client_or_404(updates["client_id"])
        updates["client_name"] = client_doc["name"]
    if "primary_recruiter_id" in updates:
        recruiter_ids, primary_recruiter_name = await validate_recruiter_assignment(updates["primary_recruiter_id"])
        updates["primary_recruiter_name"] = primary_recruiter_name
        if recruiter_ids:
            await db.work_orders.update_one({"id": order_id}, {"$addToSet": {"recruiter_ids": recruiter_ids[0]}})
    if updates:
        await db.work_orders.update_one({"id": order_id}, {"$set": updates})
    updated = await db.work_orders.find_one({"id": order_id}, {"_id": 0})
    return updated


@api_router.delete("/work-orders/{order_id}")
async def delete_work_order(order_id: str):
    await get_order_or_404(order_id)
    await db.work_orders.delete_one({"id": order_id})
    await db.candidates.update_many({}, {"$pull": {"order_ids": order_id}})
    return {"message": "Orden eliminada"}


@api_router.post("/work-orders/{order_id}/candidates", response_model=WorkOrder)
async def link_candidate_to_order(order_id: str, payload: LinkCandidateRequest):
    await get_order_or_404(order_id)
    await get_candidate_or_404(payload.candidate_id)
    await db.work_orders.update_one({"id": order_id}, {"$addToSet": {"candidate_ids": payload.candidate_id}})
    await db.candidates.update_one({"id": payload.candidate_id}, {"$addToSet": {"order_ids": order_id}})
    updated = await db.work_orders.find_one({"id": order_id}, {"_id": 0})
    return updated


@api_router.delete("/work-orders/{order_id}/candidates/{candidate_id}", response_model=WorkOrder)
async def unlink_candidate_from_order(order_id: str, candidate_id: str):
    await get_order_or_404(order_id)
    await get_candidate_or_404(candidate_id)
    await db.work_orders.update_one({"id": order_id}, {"$pull": {"candidate_ids": candidate_id}})
    await db.candidates.update_one({"id": candidate_id}, {"$pull": {"order_ids": order_id}})
    updated = await db.work_orders.find_one({"id": order_id}, {"_id": 0})
    return updated


@api_router.post("/work-orders/{order_id}/recruiters", response_model=WorkOrder)
async def link_recruiter_to_order(order_id: str, payload: LinkRecruiterRequest):
    await get_order_or_404(order_id)
    recruiter_doc = await get_recruiter_or_404(payload.recruiter_id)
    update_doc = {"$addToSet": {"recruiter_ids": payload.recruiter_id}}
    if payload.make_primary:
        update_doc["$set"] = {"primary_recruiter_id": payload.recruiter_id, "primary_recruiter_name": recruiter_doc["full_name"]}
    await db.work_orders.update_one({"id": order_id}, update_doc)
    updated = await db.work_orders.find_one({"id": order_id}, {"_id": 0})
    return updated


@api_router.delete("/work-orders/{order_id}/recruiters/{recruiter_id}", response_model=WorkOrder)
async def unlink_recruiter_from_order(order_id: str, recruiter_id: str):
    order_doc = await get_order_or_404(order_id)
    await get_recruiter_or_404(recruiter_id)
    updates = {"$pull": {"recruiter_ids": recruiter_id}}
    if order_doc.get("primary_recruiter_id") == recruiter_id:
        updates["$set"] = {"primary_recruiter_id": None, "primary_recruiter_name": None}
    await db.work_orders.update_one({"id": order_id}, updates)
    updated = await db.work_orders.find_one({"id": order_id}, {"_id": 0})
    return updated

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()